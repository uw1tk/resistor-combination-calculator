"""EEE303 Proje - Direnç Kombinasyonu Hesaplayıcı"""

import math
import tkinter as tk
from tkinter import messagebox, ttk

# Windows ekran ölçeklendirmesinde yazıların bulanık görünmesini engeller
try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    pass


# ===== 1. DEĞER OKUMA VE YAZMA =====

CARPANLAR = {
    "n": 1e-9, "u": 1e-6, "µ": 1e-6, "m": 1e-3, "R": 1, "r": 1,
    "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9,
}
ONEKLER = [
    (1e9, "G"), (1e6, "M"), (1e3, "k"), (1, ""),
    (1e-3, "m"), (1e-6, "µ"), (1e-9, "n"),
]


def iec_ayir(metin):
    """'4k7', '2R2', '1M5', 'k47' gibi ortada birim harfi olan yazımları ayırır."""
    harf_yeri = -1
    for i in range(len(metin)):
        if metin[i] in CARPANLAR:
            if harf_yeri != -1:
                return None  # Birden fazla birim harfi varsa geçersizdir
            harf_yeri = i

    # Birim harfi yoksa veya en sondaysa (örn. '4.7k') IEC formatı değildir
    if harf_yeri == -1 or harf_yeri == len(metin) - 1:
        return None

    tam = metin[:harf_yeri]
    harf = metin[harf_yeri]
    kesir = metin[harf_yeri + 1:]

    if (tam == "" or tam.isdigit()) and kesir.isdigit():
        return tam, harf, kesir
    return None


def deger_oku(metin):
    """Kullanıcının girdiği direnç metnini (örn. '4.7k', '4k7', '220') Ohm değerine çevirir."""
    s = metin.strip().replace(" ", "").replace(",", ".").rstrip("Ω")
    if not s:
        raise ValueError("Boş değer")

    iec = iec_ayir(s)
    if iec is not None:
        tam, harf, kesir = iec
        if tam == "":
            tam = "0"
        sonuc = float(f"{tam}.{kesir}") * CARPANLAR[harf]
    else:
        carpan = CARPANLAR.get(s[-1], 1)
        if s[-1] in CARPANLAR:
            s = s[:-1]
        sonuc = float(s) * carpan

    if math.isnan(sonuc) or math.isinf(sonuc):
        raise ValueError("Geçersiz sayı")
    return sonuc


def deger_yaz(ohm):
    """Ohm değerini uygun birim önekiyle (GΩ, MΩ, kΩ, Ω, mΩ, µΩ, nΩ) metne çevirir."""
    olcek, onek = ONEKLER[-1]
    for o, p in ONEKLER:
        if ohm >= o:
            olcek, onek = o, p
            break
    return f"{ohm / olcek:.6g} {onek}Ω"


def sapma_yaz(sapma):
    """Yüzde sapma değerini ekranda gösterilecek biçime çevirir."""
    if 0 < sapma < 0.005:
        return "< %0.01"
    return f"%{sapma:.2f}"


# ===== 2. DEVRE AĞACI =====

def direnc_dugumu(i, degerler):
    """Envanterdeki i. direnci temsil eden tek elemanlı devre düğümü oluşturur."""
    kullanim = [0] * len(degerler)
    kullanim[i] = 1
    return {"tip": "R", "deger": degerler[i], "kullanim": tuple(kullanim), "adet": 1}


def birlestir(a, b, tip):
    """İki alt devreyi seri veya paralel bağlayarak yeni bir düğüm döndürür."""
    kullanim = []
    for i in range(len(a["kullanim"])):
        kullanim.append(a["kullanim"][i] + b["kullanim"][i])

    ra, rb = a["deger"], b["deger"]
    if tip == "seri":
        deger = ra + rb
    else:
        deger = (ra * rb) / (ra + rb)

    return {
        "tip": tip, "deger": deger, "kullanim": tuple(kullanim),
        "adet": a["adet"] + b["adet"], "sol": a, "sag": b,
    }


def alt_dugumler(d):
    """Bir düğümün çocuk düğümlerini liste olarak döndürür."""
    if "cocuklar" in d:
        return d["cocuklar"]
    return [d["sol"], d["sag"]]


def duzlestir(d):
    """İç içe aynı tip (seri içinde seri, paralel içinde paralel) bağlantıları tek grupta toplar."""
    if d["tip"] == "R":
        return {"tip": "R", "deger": d["deger"], "kullanim": d["kullanim"], "adet": 1}

    cocuklar = []
    for c in alt_dugumler(d):
        alt = duzlestir(c)
        if alt["tip"] == d["tip"]:
            cocuklar.extend(alt["cocuklar"])
        else:
            cocuklar.append(alt)

    return {
        "tip": d["tip"], "deger": d["deger"], "kullanim": d["kullanim"],
        "adet": d["adet"], "cocuklar": cocuklar,
    }


def daha_iyi(aday, mevcut, hedef):
    """Aday devrenin mevcut en iyi çözümden daha yakın (eşitse daha az dirençli) olup olmadığını kontrol eder."""
    if mevcut is None:
        return True
    fa = abs(aday["deger"] - hedef)
    fm = abs(mevcut["deger"] - hedef)
    if abs(fa - fm) <= hedef * 1e-9:
        return aday["adet"] < mevcut["adet"]
    return fa < fm


def sapma_hesapla(d, hedef):
    """Bulunan direncin hedef değere göre yüzde sapmasını hesaplar."""
    return abs(d["deger"] - hedef) / hedef * 100


# ===== 3. ARAMA =====

MAKS_DIRENC = 500
YAKIN_ORANI = 0.6
ALTERNATIF_HAVUZU = 3
UYGUN_SAPMA = 5.0


def katmani_kirp(adaylar, kirp, yakin_orani=YAKIN_ORANI):
    """Arama katmanı çok büyüdüğünde hedefe en yakın ve farklı değer aralıklarından adayları tutar."""
    if len(adaylar) <= kirp:
        return adaylar

    yakin_kota = int(kirp * yakin_orani)
    cesit_kota = kirp - yakin_kota
    secilen = adaylar[:yakin_kota]
    kalan = adaylar[yakin_kota:]
    if cesit_kota <= 0:
        return secilen

    # Kalan adayları logaritmik aralıklara bölerek farklı direnç değerlerinden örnek seç
    deger_listesi = [t[1] for t in kalan]
    log_min = math.log(min(deger_listesi))
    aralik = math.log(max(deger_listesi)) - log_min
    if aralik <= 1e-12:
        return secilen + kalan[:cesit_kota]

    kova_gen = aralik / cesit_kota
    kovalar = {}
    for sira in range(len(kalan)):
        ld = math.log(kalan[sira][1])
        kova = min(int((ld - log_min) / kova_gen), cesit_kota - 1)
        uzaklik = abs(ld - (log_min + (kova + 0.5) * kova_gen))
        if kova not in kovalar or uzaklik < kovalar[kova][0]:
            kovalar[kova] = (uzaklik, sira)

    secilen_siralar = set()
    for _, sira in kovalar.values():
        secilen_siralar.add(sira)

    cesitli = [kalan[s] for s in sorted(secilen_siralar)]
    eksik = cesit_kota - len(cesitli)
    if eksik > 0:
        artakalan = [kalan[s] for s in range(len(kalan)) if s not in secilen_siralar]
        adim = len(artakalan) / eksik
        for j in range(eksik):
            cesitli.append(artakalan[int(j * adim)])
    return secilen + cesitli


def aday_dugumu(t):
    """Arama sırasında tutulan demet (tuple) kaydını devre düğümü sözlüğüne dönüştürür."""
    return {
        "tip": t[4], "deger": t[1], "kullanim": t[2],
        "adet": t[3], "sol": t[5], "sag": t[6],
    }


def kucuk_ara(hedef, degerler, stok, en_fazla=6, kirp=600, toplayici=None):
    """Dinamik programlama yaklaşımıyla en fazla 'en_fazla' dirençli seri/paralel kombinasyonları tarar."""
    cesit_sayisi = len(degerler)
    limit = min(en_fazla, sum(stok))
    if limit <= 0:
        return None

    esik = hedef * 1e-9
    katman = {1: [direnc_dugumu(i, degerler) for i in range(cesit_sayisi) if stok[i] > 0]}

    en_iyi = None
    for d in katman[1]:
        if daha_iyi(d, en_iyi, hedef):
            en_iyi = d

    if toplayici is not None:
        sirali_tekler = sorted(katman[1], key=lambda d: abs(d["deger"] - hedef))
        toplayici.extend(sirali_tekler[:ALTERNATIF_HAVUZU])

    if abs(en_iyi["deger"] - hedef) <= esik:
        return en_iyi

    # k = 2..limit dirençli tüm geçerli seri/paralel alt devreleri birleştir
    for k in range(2, limit + 1):
        adaylar = []
        gorulen = set()
        for i in range(1, k // 2 + 1):
            sol_liste = katman[i]
            sag_liste = katman[k - i]
            ayni = (i == k - i)
            for ai in range(len(sol_liste)):
                a = sol_liste[ai]
                ka, ra, na = a["kullanim"], a["deger"], a["adet"]
                baslangic = ai if ayni else 0
                for bi in range(baslangic, len(sag_liste)):
                    b = sag_liste[bi]
                    kb = b["kullanim"]

                    # İki alt devrenin toplam kullanımı eldeki stoğu aşıyorsa atla
                    yeni_kullanim = []
                    stok_asti = False
                    for m in range(cesit_sayisi):
                        toplam_adet = ka[m] + kb[m]
                        if toplam_adet > stok[m]:
                            stok_asti = True
                            break
                        yeni_kullanim.append(toplam_adet)
                    if stok_asti:
                        continue

                    kullanim = tuple(yeni_kullanim)
                    rb = b["deger"]
                    toplam = ra + rb
                    for tip, deger in (("seri", toplam), ("paralel", ra * rb / toplam)):
                        anahtar = (round(deger, 9), kullanim)
                        if anahtar not in gorulen:
                            gorulen.add(anahtar)
                            adaylar.append((abs(deger - hedef), deger, kullanim, na + b["adet"], tip, a, b))

        adaylar.sort(key=lambda aday: aday[0])
        katman[k] = [aday_dugumu(t) for t in katmani_kirp(adaylar, kirp)]

        if katman[k]:
            if toplayici is not None:
                toplayici.extend(katman[k][:ALTERNATIF_HAVUZU])
            if daha_iyi(katman[k][0], en_iyi, hedef):
                en_iyi = katman[k][0]
        if abs(en_iyi["deger"] - hedef) <= esik:
            break

    return en_iyi


def ikiser_birlestir(parcalar, tip):
    """Çok sayıda direnci özyineleme sınırına takılmamak için ikişer ikişer dengeli ağaç yapar."""
    while len(parcalar) > 1:
        yeni = []
        for i in range(0, len(parcalar) - 1, 2):
            yeni.append(birlestir(parcalar[i], parcalar[i + 1], tip))
        if len(parcalar) % 2 == 1:
            yeni.append(parcalar[-1])
        parcalar = yeni
    return parcalar[0]


def zincir_ara(hedef, degerler, stok, tip):
    """Çok sayıda direnç gerektiren büyük/küçük hedefler için seri veya paralel zincir kurar."""
    if tip == "seri":
        katki = degerler[:]
        ihtiyac = hedef
    else:
        katki = [1 / d for d in degerler]
        ihtiyac = 1 / hedef

    esik = ihtiyac * 1e-9
    kalan_stok = stok[:]
    parcalar = []

    sirali_indeksler = sorted(range(len(katki)), key=lambda i: katki[i], reverse=True)
    for i in sirali_indeksler:
        while kalan_stok[i] > 0 and katki[i] <= ihtiyac + esik and len(parcalar) < MAKS_DIRENC:
            parcalar.append(direnc_dugumu(i, degerler))
            kalan_stok[i] -= 1
            ihtiyac -= katki[i]

    if not parcalar:
        return []

    zincir = ikiser_birlestir(parcalar, tip)
    adaylar = [zincir]
    kalan_hak = min(5, MAKS_DIRENC - len(parcalar))

    # Zincirden arta kalan fark için küçük aramayla ince ayar dene
    if ihtiyac > esik and sum(kalan_stok) > 0 and kalan_hak > 0:
        kalan_direnc = ihtiyac if tip == "seri" else 1 / ihtiyac
        ek = kucuk_ara(kalan_direnc, degerler, kalan_stok, en_fazla=kalan_hak)
        if ek is not None:
            adaylar.append(birlestir(zincir, ek, tip))
    return adaylar


def alternatifleri_sec(havuz, hedef):
    """Bulunan adaylar içinden yalnızca En Hassas, Dengeli ve En Az Dirençli seçenekleri belirler."""
    def hata(d):
        return abs(d["deger"] - hedef)

    esik = hedef * 1e-9
    benzersiz = {}
    for d in havuz:
        anahtar = (f"{d['deger']:.12g}", d["kullanim"])
        if anahtar not in benzersiz or d["adet"] < benzersiz[anahtar]["adet"]:
            benzersiz[anahtar] = d

    adaylar = sorted(benzersiz.values(), key=lambda d: (d["adet"], hata(d)))

    # Daha az dirençle daha düşük hata veren (baskın) çözümleri ayır
    pareto = []
    for d in adaylar:
        if not pareto or hata(d) < hata(pareto[-1]) - esik:
            pareto.append(d)

    en_hassas = pareto[-1]
    en_az = pareto[0]
    for d in pareto:
        if sapma_hesapla(d, hedef) <= UYGUN_SAPMA:
            en_az = d
            break

    adetler = [d["adet"] for d in pareto]
    loglar = [math.log10(sapma_hesapla(d, hedef) + 1e-6) for d in pareto]
    a_min, a_aralik = min(adetler), (max(adetler) - min(adetler)) or 1
    l_min, l_aralik = min(loglar), (max(loglar) - min(loglar)) or 1

    def puan(d):
        adet_puani = (d["adet"] - a_min) / a_aralik
        hata_puani = (math.log10(sapma_hesapla(d, hedef) + 1e-6) - l_min) / l_aralik
        return adet_puani + hata_puani

    digerleri = [d for d in pareto if d is not en_hassas and d is not en_az]
    digerleri.sort(key=puan)
    dengeli = [d for d in digerleri if sapma_hesapla(d, hedef) <= UYGUN_SAPMA]

    secimler = []

    def ekle(ad, d):
        for s in secimler:
            if s[1] is d:
                s[0] += " · " + ad
                return
        secimler.append([ad, d])

    ekle("En Hassas", en_hassas)
    if dengeli:
        ekle("Dengeli", dengeli[0])
    ekle("En Az Dirençli", en_az)

    return secimler


def devreyi_coz(hedef, envanter):
    """Tüm arama yöntemlerini birleştirip kullanıcıya sunulacak çözüm seçeneklerini üretir."""
    degerler = [k[0] for k in envanter]
    stok = [k[1] for k in envanter]

    havuz = []
    havuz.append(kucuk_ara(hedef, degerler, stok, toplayici=havuz))
    havuz.extend(zincir_ara(hedef, degerler, stok, "seri"))
    havuz.extend(zincir_ara(hedef, degerler, stok, "paralel"))
    havuz = [d for d in havuz if d is not None]

    sonuclar = []
    for ad, d in alternatifleri_sec(havuz, hedef):
        sonuclar.append({"ad": ad, "cozum": duzlestir(d)})
    return sonuclar


def adimlari_cikar(kok):
    """Devre ağacını gezerek dirençlere R1, R2... ve gruplara G1, G2... etiketleri verir."""
    adimlar = []
    r_no = 0
    g_no = 0

    def gez(d):
        nonlocal r_no, g_no
        if d["tip"] == "R":
            r_no += 1
            d["etiket"] = f"R{r_no}"
        else:
            parcalar = [gez(alt) for alt in alt_dugumler(d)]
            g_no += 1
            d["etiket"] = f"G{g_no}"
            adimlar.append((d["etiket"], parcalar, d["tip"], d["deger"]))
        return (d["etiket"], d["deger"], d["tip"])

    gez(kok)
    return adimlar


def parcalari_yaz(parcalar):
    """Aynı değerdeki ardışık dirençleri okunaklı şekilde gruplayarak kurulum metni üretir."""
    metinler = []
    i = 0
    while i < len(parcalar):
        etiket, deger, tip = parcalar[i]
        j = i
        if tip == "R":
            while (j + 1 < len(parcalar) and parcalar[j + 1][2] == "R"
                   and math.isclose(parcalar[j + 1][1], deger, rel_tol=1e-9)):
                j += 1
        adet = j - i + 1
        if adet == 1:
            metinler.append(f"{etiket} ({deger_yaz(deger)})")
        elif adet <= 6:
            etiketler = ", ".join([p[0] for p in parcalar[i:j + 1]])
            metinler.append(f"{etiketler} (her biri {deger_yaz(deger)})")
        else:
            metinler.append(f"{etiket}–{parcalar[j][0]} ({adet} × {deger_yaz(deger)})")
        i = j + 1

    ayirici = " ile " if len(metinler) == 2 else ", "
    return ayirici.join(metinler)


# ===== 4. RENK KODU =====

RENKLER = {
    0: ("Siyah", "#000000"), 1: ("Kahverengi", "#8B4513"), 2: ("Kırmızı", "#E02020"),
    3: ("Turuncu", "#F28C28"), 4: ("Sarı", "#F2D21B"), 5: ("Yeşil", "#2E8B57"),
    6: ("Mavi", "#1E5AD7"), 7: ("Mor", "#8A2BE2"), 8: ("Gri", "#808080"),
    9: ("Beyaz", "#FFFFFF"), -1: ("Altın", "#D4AF37"), -2: ("Gümüş", "#C0C0C0"),
}


def renk_bantlari(ohm):
    """Verilen Ohm değerinin 4 bantlı standart direnç renk kodunu hesaplar."""
    us = 0
    sayi = ohm
    while sayi >= 99.5 and us < 9:
        sayi /= 10
        us += 1
    while sayi < 9.95 and us > -2:
        sayi *= 10
        us -= 1
    haneler = min(round(sayi), 99)
    return [RENKLER[haneler // 10], RENKLER[haneler % 10], RENKLER[us], RENKLER[-1]]


# ===== 5. TEMA VE ŞEMA ÇİZİMİ =====

TEMA = {
    "arka": "#141615", "kart": "#1C1F1D", "kenar": "#2E3330",
    "dugme": "#262B28", "dugme_aktif": "#343B37",
    "vurgu": "#D9822B", "vurgu_aktif": "#B86B1F", "vurgu_yazi": "#141615",
    "yazi": "#E6E8E6", "soluk": "#8C948F",
    "secili": "#2B3831", "secili_yazi": "#E6E8E6",
    "zemin": "#101713", "izgara": "#283B30",
    "tel": "#C8CFCB", "sembol": "#E0A458",
    "iyi": "#4ADE80", "orta": "#FBBF24", "kotu": "#F87171",
    "seri": "#4ADE80", "paralel": "#E0A458",
    "govde_dolgu": "#D6C7A1", "govde_kenar": "#8B7D5B", "bacak": "#7A827D",
}

R_GEN, R_YUK, BOSLUK, KOL = 108, 64, 20, 26


def tel(c, *noktalar):
    """Şema tuvali (Canvas) üzerine devre bağlantı teli çizer."""
    c.create_line(*noktalar, fill=TEMA["tel"], width=2, capstyle="projecting", joinstyle="miter")


def boyut_hesapla(d):
    """Her alt devrenin şemada kaplayacağı piksel genişlik (w) ve yüksekliğini (h) özyinelemeli hesaplar."""
    if d["tip"] == "R":
        d["w"], d["h"] = R_GEN, R_YUK
        return

    cocuklar = alt_dugumler(d)
    for alt in cocuklar:
        boyut_hesapla(alt)

    araliklar = BOSLUK * (len(cocuklar) - 1)
    if d["tip"] == "seri":
        d["w"] = sum([alt["w"] for alt in cocuklar]) + araliklar
        d["h"] = max([alt["h"] for alt in cocuklar])
    else:
        d["w"] = max([alt["w"] for alt in cocuklar]) + 2 * KOL
        d["h"] = sum([alt["h"] for alt in cocuklar]) + araliklar


def direnc_sembolu(c, x, y, d):
    """Tek bir direnci IEEE zikzak sembolü, etiketi ve değeriyle çizer."""
    boy, genlik = 52, 9
    adim = boy / 12
    bas = x + (d["w"] - boy) / 2
    bit = bas + boy

    tel(c, x, y, bas, y)
    tel(c, bit, y, x + d["w"], y)

    zikzak = [bas, y]
    for k in range(6):
        sapma_y = -genlik if k % 2 == 0 else genlik
        zikzak.extend([bas + adim * (1 + 2 * k), y + sapma_y])
    zikzak.extend([bit, y])

    c.create_line(*zikzak, fill=TEMA["sembol"], width=2, capstyle="round", joinstyle="miter")
    orta_x = x + d["w"] / 2
    c.create_text(orta_x, y - 21, text=d["etiket"], fill=TEMA["yazi"], font=("Consolas", 10, "bold"))
    c.create_text(orta_x, y + 21, text=deger_yaz(d["deger"]), fill=TEMA["soluk"], font=("Consolas", 9))


def ciz(c, d, x, y):
    """Devre ağacını özyinelemeli olarak seri ve paralel kollar halinde tuvale çizer."""
    orta = y + d["h"] / 2
    if d["tip"] == "R":
        direnc_sembolu(c, x, orta, d)
        return

    cocuklar = alt_dugumler(d)
    if d["tip"] == "seri":
        xk = x
        for sira in range(len(cocuklar)):
            alt = cocuklar[sira]
            ciz(c, alt, xk, orta - alt["h"] / 2)
            xk += alt["w"]
            if sira < len(cocuklar) - 1:
                tel(c, xk, orta, xk + BOSLUK, orta)
                xk += BOSLUK
    else:
        x_ayir = x + KOL / 2
        x_birles = x + d["w"] - KOL / 2
        tel(c, x, orta, x_ayir, orta)
        tel(c, x_birles, orta, x + d["w"], orta)

        kol_y = y
        merkezler = []
        for alt in cocuklar:
            alt_x = x + KOL + (d["w"] - 2 * KOL - alt["w"]) / 2
            alt_orta = kol_y + alt["h"] / 2
            merkezler.append(alt_orta)
            tel(c, x_ayir, alt_orta, alt_x, alt_orta)
            ciz(c, alt, alt_x, kol_y)
            tel(c, alt_x + alt["w"], alt_orta, x_birles, alt_orta)
            kol_y += alt["h"] + BOSLUK

        # Paralel kolların birleştiği lehim noktalarını çiz
        noktalar = set(merkezler[1:-1]) | {orta}
        for xn in (x_ayir, x_birles):
            tel(c, xn, merkezler[0], xn, merkezler[-1])
            for ny in noktalar:
                c.create_oval(
                    xn - 3.5, ny - 3.5, xn + 3.5, ny + 3.5,
                    fill=TEMA["tel"], outline=TEMA["zemin"], width=1,
                )


# ===== 6. ARAYÜZ FONKSİYONLARI =====

HIZLI_DEGERLER = {
    "Ω":  [1, 10, 22, 47, 68, 100, 150, 220, 330, 470, 560, 680],
    "kΩ": [1e3, 1.5e3, 2.2e3, 3.3e3, 4.7e3, 6.8e3, 10e3, 22e3, 33e3, 47e3, 100e3, 470e3],
    "MΩ": [1e6, 1.2e6, 1.5e6, 2e6, 2.2e6, 2.7e6, 3.3e6, 3.9e6, 4.7e6, 5.6e6, 6.8e6, 10e6],
}
HIZLI_SUTUN = 6


def stil_ayarla():
    """Tüm ttk arayüz bileşenlerinin koyu tema renklerini ve yazı tiplerini ayarlar."""
    s = ttk.Style()
    s.theme_use("clam")
    s.configure(
        ".", background=TEMA["arka"], foreground=TEMA["yazi"], font=("Segoe UI", 10),
        bordercolor=TEMA["kenar"], lightcolor=TEMA["arka"], darkcolor=TEMA["arka"],
        focuscolor=TEMA["arka"],
    )
    s.configure("TFrame", background=TEMA["arka"])
    s.configure(
        "Kart.TFrame", background=TEMA["kart"], bordercolor=TEMA["kenar"],
        lightcolor=TEMA["kenar"], darkcolor=TEMA["kenar"], relief="solid", borderwidth=1,
    )
    s.configure("KartIc.TFrame", background=TEMA["kart"], relief="flat", borderwidth=0)

    etiket_stilleri = (
        ("TLabel", "arka", "yazi", None),
        ("Kart.TLabel", "kart", "yazi", None),
        ("KartBaslik.TLabel", "kart", "yazi", ("Segoe UI", 10, "bold")),
        ("Soluk.TLabel", "kart", "soluk", ("Segoe UI", 9)),
        ("ArkaSoluk.TLabel", "arka", "soluk", ("Segoe UI", 9)),
        ("MetrikEtiket.TLabel", "kart", "soluk", ("Segoe UI", 8, "bold")),
        ("Metrik.TLabel", "kart", "yazi", ("Consolas", 16, "bold")),
        ("Baslik.TLabel", "arka", "yazi", ("Segoe UI", 15, "bold")),
    )
    for ad, arka, yazi, font in etiket_stilleri:
        if font is not None:
            s.configure(ad, background=TEMA[arka], foreground=TEMA[yazi], font=font)
        else:
            s.configure(ad, background=TEMA[arka], foreground=TEMA[yazi])

    s.configure(
        "TEntry", fieldbackground=TEMA["zemin"], foreground=TEMA["yazi"],
        insertcolor=TEMA["yazi"], selectbackground=TEMA["secili"],
        selectforeground=TEMA["secili_yazi"], bordercolor=TEMA["kenar"],
        lightcolor=TEMA["zemin"], darkcolor=TEMA["zemin"], relief="solid",
        borderwidth=1, padding=(8, 6),
    )
    s.map("TEntry", bordercolor=[("focus", TEMA["vurgu"])])

    s.configure(
        "TButton", background=TEMA["dugme"], foreground=TEMA["yazi"],
        bordercolor=TEMA["kenar"], lightcolor=TEMA["dugme"], darkcolor=TEMA["dugme"],
        focuscolor=TEMA["dugme"], relief="solid", borderwidth=1, padding=(12, 6),
    )
    da = [("pressed", TEMA["dugme_aktif"]), ("active", TEMA["dugme_aktif"])]
    s.map("TButton", background=da, lightcolor=da, darkcolor=da, foreground=[("active", TEMA["yazi"])])

    s.configure(
        "Ana.TButton", background=TEMA["vurgu"], foreground=TEMA["vurgu_yazi"],
        font=("Segoe UI", 11, "bold"), bordercolor=TEMA["vurgu"],
        lightcolor=TEMA["vurgu"], darkcolor=TEMA["vurgu"], focuscolor=TEMA["vurgu"],
        relief="solid", borderwidth=1, padding=(12, 10),
    )
    va = [("disabled", TEMA["dugme"]), ("pressed", TEMA["vurgu_aktif"]), ("active", TEMA["vurgu_aktif"])]
    s.map(
        "Ana.TButton", background=va, lightcolor=va, darkcolor=va,
        bordercolor=[("disabled", TEMA["kenar"])] + va[1:],
        foreground=[("disabled", TEMA["soluk"]), ("active", TEMA["vurgu_yazi"])],
    )

    s.configure(
        "Treeview", background=TEMA["kart"], fieldbackground=TEMA["kart"],
        foreground=TEMA["yazi"], rowheight=28, bordercolor=TEMA["kenar"],
        lightcolor=TEMA["kart"], darkcolor=TEMA["kart"], relief="solid", borderwidth=1,
    )
    s.configure(
        "Treeview.Heading", background=TEMA["dugme"], foreground=TEMA["soluk"],
        bordercolor=TEMA["kenar"], lightcolor=TEMA["dugme"], darkcolor=TEMA["dugme"],
        font=("Segoe UI", 9, "bold"), relief="flat", padding=(6, 5),
    )
    s.map("Treeview.Heading", background=[("active", TEMA["dugme_aktif"])])
    s.map("Treeview", background=[("selected", TEMA["secili"])],
          foreground=[("selected", TEMA["secili_yazi"])])

    s.configure(
        "TScrollbar", background=TEMA["dugme"], troughcolor=TEMA["kart"],
        bordercolor=TEMA["kenar"], arrowcolor=TEMA["soluk"],
        lightcolor=TEMA["dugme"], darkcolor=TEMA["dugme"], relief="flat", borderwidth=1,
    )
    s.map("TScrollbar", background=[("active", TEMA["dugme_aktif"])])


def kart(ebeveyn, baslik):
    """Başlıklı çerçeve (kart) bileşeni oluşturur."""
    k = ttk.Frame(ebeveyn, style="Kart.TFrame", padding=12)
    ttk.Label(k, text=baslik, style="KartBaslik.TLabel").pack(anchor="w", pady=(0, 8))
    return k


def giris_satiri(form, satir, etiket):
    """Etiket ve metin giriş kutusundan oluşan bir form satırı oluşturur."""
    ttk.Label(form, text=etiket, style="Kart.TLabel").grid(row=satir, column=0, sticky="w", pady=4)
    giris = ttk.Entry(form, width=16, font=("Consolas", 11))
    giris.grid(row=satir, column=1, sticky="ew", padx=(10, 0), pady=4)
    return giris


def duz_dugme(ebeveyn, metin, komut, font, arka=TEMA["kart"], padx=None, pady=None, genislik=None, hizalama="center"):
    """Temaya uygun düz kenarlıklı tk.Button bileşeni oluşturur."""
    dugme = tk.Button(
        ebeveyn, text=metin, command=komut, font=font,
        relief="flat", bd=0, cursor="hand2", justify=hizalama,
        fg=TEMA["yazi"], bg=arka,
        activeforeground=TEMA["yazi"], activebackground=TEMA["dugme_aktif"],
        highlightthickness=1, highlightbackground=TEMA["kenar"], highlightcolor=TEMA["kenar"],
    )
    if padx is not None:
        dugme.config(padx=padx)
    if pady is not None:
        dugme.config(pady=pady)
    if genislik is not None:
        dugme.config(width=genislik)
    return dugme


def sekme_vurgu(dugme, secili, kalin=1):
    """Seçili olan sekme veya çözüm düğmesini vurgular."""
    renk = TEMA["vurgu"] if secili else TEMA["kenar"]
    yazi = TEMA["secili_yazi"] if secili else TEMA["yazi"]
    arka = TEMA["secili"] if secili else TEMA["kart"]
    dugme.config(
        fg=yazi, bg=arka, activeforeground=yazi, activebackground=TEMA["dugme_aktif"],
        highlightthickness=kalin if secili else 1, highlightbackground=renk, highlightcolor=renk,
    )


def envantere_ekle(deger, adet):
    """Direnci envantere ekler; aynı değer zaten varsa mevcut adedin üzerine toplar."""
    satirlar = tablo.get_children()
    bulundu = False
    satir = None

    for i in range(len(envanter)):
        mevcut_deger, mevcut_adet = envanter[i]
        if math.isclose(mevcut_deger, deger, rel_tol=1e-9):
            adet += mevcut_adet
            envanter[i] = (deger, adet)
            satir = satirlar[i]
            bulundu = True
            break

    if not bulundu:
        envanter.append((deger, adet))
        satir = tablo.insert("", "end")

    renk_isimleri = "-".join([bant[0] for bant in renk_bantlari(deger)[:3]])
    tablo.item(satir, values=(deger_yaz(deger), adet, renk_isimleri, "Sil"))
    tablo.selection_set(satir)
    tablo.see(satir)


def ekle():
    """Giriş kutularından okunan direnç ve adedi doğrulayarak envantere ekler."""
    try:
        deger = deger_oku(e_deger.get())
        adet = int(e_adet.get())
    except ValueError:
        messagebox.showerror("Hatalı giriş", "Değer ve adet sayı olmalı (ör. 4.7k / 4k7 ve 10).")
        return

    if deger <= 0 or adet <= 0:
        messagebox.showerror("Hatalı giriş", "Değer ve adet sıfırdan büyük olmalı.")
        return

    envantere_ekle(deger, adet)
    e_deger.delete(0, "end")
    e_adet.delete(0, "end")
    e_deger.focus_set()


def hizli_ekle(deger):
    """Hızlı ekle butonundan seçilen standart direnci adet kutusundaki sayı kadar (boşsa 1) ekler."""
    metin = e_adet.get().strip()
    adet = 1
    if metin:
        try:
            adet = int(metin)
        except ValueError:
            adet = 0
        if adet <= 0:
            messagebox.showerror("Hatalı giriş", "Adet sıfırdan büyük bir tam sayı olmalı (ya da boş bırakın).")
            return
    envantere_ekle(deger, adet)


def kisa_yaz(ohm):
    """Hızlı ekle düğmeleri için kısa direnç metni döndürür (örn. '4.7k')."""
    return deger_yaz(ohm).replace(" ", "").replace("Ω", "")


def hizli_olcek_sec(olcek):
    """Hızlı ekle panelinde Ω / kΩ / MΩ sekmesini değiştirir ve düğmeleri yeniler."""
    for ad, dugme in olcek_dugmeleri.items():
        sekme_vurgu(dugme, ad == olcek)

    for parca in hizli_izgara.winfo_children():
        parca.destroy()

    deger_listesi = HIZLI_DEGERLER[olcek]
    for i in range(len(deger_listesi)):
        ohm = deger_listesi[i]
        dugme = duz_dugme(
            hizli_izgara, kisa_yaz(ohm), lambda v=ohm: hizli_ekle(v),
            ("Consolas", 10, "bold"), arka=TEMA["dugme"], pady=3,
        )
        dugme.grid(row=i // HIZLI_SUTUN, column=i % HIZLI_SUTUN, sticky="ew", padx=2, pady=2)


def enter_tusu(event):
    """Direnç/adet kutularında Enter tuşuna basıldığında akıllı geçiş, ekleme veya hesaplama yapar."""
    if not e_deger.get().strip() and not e_adet.get().strip():
        hesapla()
    elif not e_adet.get().strip():
        e_adet.focus_set()
    else:
        ekle()


def satiri_sil(satir):
    """Envanter tablosundan verilen satırı ve listedeki karşılığını siler."""
    envanter.pop(tablo.index(satir))
    tablo.delete(satir)
    if not envanter:
        renk_goster(None)


def secileni_sil(event):
    """Delete tuşuna basıldığında tabloda seçili satırları siler."""
    for satir in tablo.selection():
        satiri_sil(satir)


def tablo_tiklandi(event):
    """Tablodaki 'Sil' sütununa tıklandığında ilgili satırı kaldırır."""
    if tablo.identify_column(event.x) == "#4":
        satir = tablo.identify_row(event.y)
        if satir:
            satiri_sil(satir)
            return "break"


def tablo_fare(event):
    """Fare 'Sil' sütunu üzerindeyken imleci el işaretine çevirir."""
    uzerinde = (tablo.identify_column(event.x) == "#4") and (tablo.identify_row(event.y) != "")
    tablo.config(cursor="hand2" if uzerinde else "")


def temizle():
    """Envanteri, sonuç kutularını, kurulum adımlarını ve şemayı sıfırlar."""
    envanter.clear()
    for satir in tablo.get_children():
        tablo.delete(satir)
    renk_goster(None)
    for etiket in metrikler.values():
        etiket.config(text="—", foreground=TEMA["yazi"])
    adimlari_yaz("", [])
    sonuc_durumu["hedef"] = None
    sonuc_durumu["envanter"] = []
    sonuc_durumu["alternatifler"] = []
    sonuc_durumu["secili"] = 0
    sonuc_durumu["son_cozum"] = None
    alternatif_cubugunu_kur([])
    bos_sema_izgarasi()


def secim_degisti(event):
    """Envanter tablosunda bir satır seçildiğinde onun renk kodunu gösterir."""
    secim = tablo.selection()
    if secim:
        renk_goster(envanter[tablo.index(secim[0])][0])


def renk_goster(ohm):
    """Seçili direncin fiziksel gövdesini ve 4 renk bandını çizer."""
    renk_canvas.delete("all")
    if ohm is None:
        renk_yazi.config(text="Tablodan bir direnç seç")
        return

    bantlar = renk_bantlari(ohm)
    renk_yazi.config(text=f"{deger_yaz(ohm)}: " + ", ".join([b[0] for b in bantlar]))
    renk_canvas.create_line(10, 28, 300, 28, fill=TEMA["bacak"], width=3)
    renk_canvas.create_rectangle(
        80, 8, 230, 48, fill=TEMA["govde_dolgu"], outline=TEMA["govde_kenar"], width=1,
    )
    bant_konumlari = (98, 124, 150, 204)
    for i in range(4):
        x = bant_konumlari[i]
        renk_canvas.create_rectangle(x, 9, x + 12, 47, fill=bantlar[i][1], outline=TEMA["govde_kenar"])


def sapma_rengi(sapma):
    """Sapma yüzdesine göre yeşil, sarı veya kırmızı gösterge rengi döndürür."""
    if sapma <= 2:
        return TEMA["iyi"]
    elif sapma <= 10:
        return TEMA["orta"]
    return TEMA["kotu"]


def hesapla(event=None):
    """Hedef direnci doğrular, çözümleri hesaplar ve arayüzde gösterir."""
    if hesap_durumu["calisiyor"]:
        return

    try:
        hedef = deger_oku(e_hedef.get())
    except ValueError:
        messagebox.showerror("Hatalı giriş", "Hedef direnç geçerli bir sayı olmalı (ör. 3.3k veya 3k3).")
        return

    if hedef <= 0:
        messagebox.showerror("Hatalı giriş", "Hedef direnç sıfırdan büyük olmalı.")
        return
    if not envanter:
        messagebox.showerror("Envanter boş", "Önce en az bir direnç ekleyin.")
        return

    # Hesaplama boyunca düğmeyi pasif yapıp bekleme imlecini ekrana yansıt
    hesap_durumu["calisiyor"] = True
    hesap_dugmesi.state(["disabled"])
    hesap_dugmesi.config(text="Hesaplanıyor...")
    pencere.config(cursor="watch")
    pencere.update_idletasks()

    try:
        envanter_kopyasi = list(envanter)
        alternatifler = devreyi_coz(hedef, envanter_kopyasi)
        for alt in alternatifler:
            alt["adimlar"] = adimlari_cikar(alt["cozum"])
        hesap_bitti(hedef, envanter_kopyasi, alternatifler)
    except Exception as hata:
        messagebox.showerror("Hesaplama hatası", f"Hesaplama sırasında bir hata oluştu:\n{hata}")
    finally:
        hesap_durumu["calisiyor"] = False
        hesap_dugmesi.state(["!disabled"])
        hesap_dugmesi.config(text="Hesapla")
        pencere.config(cursor="")


def hesap_bitti(hedef, envanter_kopyasi, alternatifler):
    """Bulunan çözümleri kaydeder, ekrana yansıtır ve sınır uyarısını kontrol eder."""
    sonuc_durumu["hedef"] = hedef
    sonuc_durumu["envanter"] = envanter_kopyasi
    sonuc_durumu["alternatifler"] = alternatifler
    sonuc_durumu["secili"] = 0

    alternatif_cubugunu_kur(alternatifler)
    alternatif_sec(0)

    en_hassas = alternatifler[0]["cozum"]
    if en_hassas["adet"] >= MAKS_DIRENC and sapma_hesapla(en_hassas, hedef) > 0.01:
        messagebox.showwarning(
            "Direnç sınırına ulaşıldı",
            f"Bu hedefe ulaşmak için {MAKS_DIRENC}'den fazla direnç gerekiyor.\n\n"
            f"Programın hızlı çalışması ve bilgisayarın belleğini doldurmaması için "
            f"bir devrede en fazla {MAKS_DIRENC} direnç kullanılıyor. Gösterilen sonuç, "
            f"bu sınırla ulaşılabilen en yakın değerdir.",
        )


def alternatif_cubugunu_kur(alternatifler):
    """Üstteki çözüm seçim düğmelerini oluşturur."""
    for parca in alternatif_cubugu.winfo_children():
        parca.destroy()
    alternatif_dugmeleri.clear()

    for i in range(3):
        alternatif_cubugu.columnconfigure(i, weight=0, uniform="")

    if not alternatifler:
        ttk.Label(
            alternatif_cubugu, text="Hesapladıktan sonra alternatif çözümler burada listelenir.",
            style="ArkaSoluk.TLabel",
        ).grid(row=0, column=0, sticky="w", padx=4, pady=2)
        return

    hedef = sonuc_durumu["hedef"]
    for i in range(len(alternatifler)):
        alt = alternatifler[i]
        sapma = sapma_hesapla(alt["cozum"], hedef)
        alternatif_cubugu.columnconfigure(i, weight=1, uniform="alternatif")
        metin = f"{alt['ad']}\n{alt['cozum']['adet']} direnç · {sapma_yaz(sapma)}"
        dugme = duz_dugme(
            alternatif_cubugu, metin, lambda sira=i: alternatif_sec(sira),
            ("Segoe UI", 9, "bold"), padx=10, pady=7, hizalama="center",
        )
        dugme.grid(row=0, column=i, sticky="ew", padx=4)
        alternatif_dugmeleri.append(dugme)


def alternatif_sec(sira):
    """Seçilen çözümün metriklerini, kurulum adımlarını ve şemasını ekranda gösterir."""
    alternatifler = sonuc_durumu["alternatifler"]
    if sira >= len(alternatifler):
        return

    sonuc_durumu["secili"] = sira
    for i in range(len(alternatif_dugmeleri)):
        sekme_vurgu(alternatif_dugmeleri[i], i == sira, kalin=2)

    hedef = sonuc_durumu["hedef"]
    secilen_envanter = sonuc_durumu["envanter"]
    cozum = alternatifler[sira]["cozum"]
    sonuc_durumu["son_cozum"] = cozum

    sapma = sapma_hesapla(cozum, hedef)
    renk = sapma_rengi(sapma)
    metrikler["Hedef"].config(text=deger_yaz(hedef), foreground=TEMA["yazi"])
    metrikler["Bulunan"].config(text=deger_yaz(cozum["deger"]), foreground=renk)
    metrikler["Sapma"].config(text=sapma_yaz(sapma), foreground=renk)
    metrikler["Direnç sayısı"].config(text=str(cozum["adet"]), foreground=TEMA["yazi"])

    kullanilan = []
    for i in range(len(cozum["kullanim"])):
        adet = cozum["kullanim"][i]
        if adet > 0:
            kullanilan.append(f"{adet} × {deger_yaz(secilen_envanter[i][0])}")

    adimlari_yaz(", ".join(kullanilan), alternatifler[sira]["adimlar"])
    semayi_ciz(cozum)


def adimlari_yaz(kullanilan, adimlar):
    """Kurulum adımları metin kutusunu günceller."""
    adim_kutusu.config(state="normal")
    adim_kutusu.delete("1.0", "end")
    if kullanilan:
        adim_kutusu.insert("end", f"Kullanılan: {kullanilan}\n\n", "kalin")
        if not adimlar:
            adim_kutusu.insert("end", "Tek direnç yeterli, bağlantı gerekmiyor.\n")
    for grup, parcalar, tip, deger in adimlar:
        adim_kutusu.insert("end", f"{grup}: {parcalari_yaz(parcalar)} ")
        adim_kutusu.insert("end", tip, tip)
        adim_kutusu.insert("end", f" bağla -> {deger_yaz(deger)}\n")
    adim_kutusu.config(state="disabled")


def nokta_izgara_ciz(w, h):
    """Şema arka planındaki noktalı ızgarayı çizer."""
    renk = TEMA["izgara"]
    for gx in range(20, min(int(w), 6000), 20):
        for gy in range(20, min(int(h), 4000), 20):
            sema.create_rectangle(gx, gy, gx + 2, gy + 2, fill=renk, outline="")


def bos_sema_izgarasi():
    """Devre yokken şema alanını yalnızca noktalı ızgarayla doldurur."""
    sema.delete("all")
    w = max(sema.winfo_width(), 640)
    h = max(sema.winfo_height(), 360)
    nokta_izgara_ciz(w, h)
    sema.configure(scrollregion=(0, 0, w, h))


def sema_boyutu_degisti(event):
    """Pencere yeniden boyutlandırıldığında şemayı yeni alana göre tekrar çizer."""
    if sonuc_durumu["son_cozum"] is not None:
        semayi_ciz(sonuc_durumu["son_cozum"], basa_al=False)
    else:
        bos_sema_izgarasi()


def terminal_ciz(tx, ty, ad):
    """Devrenin A ve B giriş/çıkış bağlantı uçlarını çizer."""
    sema.create_oval(tx - 5, ty - 5, tx + 5, ty + 5, fill=TEMA["zemin"], outline=TEMA["vurgu"], width=2)
    sema.create_oval(tx - 1.5, ty - 1.5, tx + 1.5, ty + 1.5, fill=TEMA["vurgu"], outline="")
    sema.create_text(tx, ty - 17, text=ad, fill=TEMA["vurgu"], font=("Consolas", 11, "bold"))


def semayi_ciz(cozum, basa_al=True):
    """Çözülen devrenin tüm şemasını, ızgarasını ve A/B terminallerini çizer."""
    sonuc_durumu["son_cozum"] = cozum
    sema.delete("all")
    boyut_hesapla(cozum)

    uc = 44
    w = max(sema.winfo_width(), cozum["w"] + 2 * uc + 72)
    h = max(sema.winfo_height(), cozum["h"] + 72)
    nokta_izgara_ciz(w, h)

    x = (w - cozum["w"]) / 2
    y = (h - cozum["h"]) / 2
    orta = y + cozum["h"] / 2

    tel(sema, x - uc, orta, x, orta)
    tel(sema, x + cozum["w"], orta, x + cozum["w"] + uc, orta)
    ciz(sema, cozum, x, y)
    for tx, ad in ((x - uc, "A"), (x + cozum["w"] + uc, "B")):
        terminal_ciz(tx, orta, ad)

    sema.configure(scrollregion=(0, 0, w, h))
    if basa_al:
        sema.xview_moveto(0)
        sema.yview_moveto(0)


# ===== 7. PENCERE VE GLOBAL BİLEŞENLER =====

envanter = []
hesap_durumu = {"calisiyor": False}
sonuc_durumu = {"hedef": None, "envanter": [], "alternatifler": [], "secili": 0, "son_cozum": None}
alternatif_dugmeleri = []
olcek_dugmeleri = {}

pencere = tk.Tk()
pencere.title("Direnç Kombinasyonu Hesaplayıcı")
pencere.geometry("1240x830")
pencere.minsize(1020, 710)
pencere.configure(bg=TEMA["arka"])
stil_ayarla()

ust_bar = ttk.Frame(pencere, padding=(16, 14, 16, 0))
ust_bar.pack(fill="x")
ttk.Label(ust_bar, text="Direnç Kombinasyonu Hesaplayıcı", style="Baslik.TLabel").pack(side="left")

govde = ttk.Frame(pencere, padding=16)
govde.pack(fill="both", expand=True)
sol = ttk.Frame(govde, width=460)
sol.pack(side="left", fill="y", padx=(0, 12))
sol.pack_propagate(False)
sag = ttk.Frame(govde)
sag.pack(side="left", fill="both", expand=True)

# Sol Panel - Girişler
giris_karti = kart(sol, "Girişler")
giris_karti.pack(fill="x")
form = ttk.Frame(giris_karti, style="KartIc.TFrame")
form.pack(fill="x")
form.columnconfigure(1, weight=1)
e_hedef = giris_satiri(form, 0, "Hedef direnç")
e_deger = giris_satiri(form, 1, "Direnç değeri")
e_adet = giris_satiri(form, 2, "Adet")
ttk.Label(
    giris_karti, text="Örnek: 220, 4.7k, 4k7, 2R2, 1M5, 470R, 100m", style="Soluk.TLabel",
).pack(anchor="w", pady=(4, 8))

e_hedef.bind("<Return>", hesapla)
e_deger.bind("<Return>", enter_tusu)
e_adet.bind("<Return>", enter_tusu)

butonlar = ttk.Frame(giris_karti, style="KartIc.TFrame")
butonlar.pack(fill="x")
ttk.Button(butonlar, text="Envantere ekle", command=ekle).pack(side="left", fill="x", expand=True)
ttk.Button(butonlar, text="Temizle", command=temizle).pack(side="left", padx=(6, 0))

# Sol Panel Alt - Hesapla, Renk Kodu ve Hızlı Ekle
hesap_dugmesi = ttk.Button(sol, text="Hesapla", style="Ana.TButton", command=hesapla)
hesap_dugmesi.pack(side="bottom", fill="x")

renk_karti = kart(sol, "Renk kodu")
renk_karti.pack(side="bottom", fill="x", pady=10)
renk_canvas = tk.Canvas(renk_karti, height=56, bg=TEMA["kart"], highlightthickness=0)
renk_canvas.pack(fill="x")
renk_yazi = ttk.Label(renk_karti, style="Soluk.TLabel", wraplength=400)
renk_yazi.pack(anchor="w", pady=(4, 0))
renk_goster(None)

hizli_karti = kart(sol, "Hızlı ekle")
hizli_karti.pack(side="bottom", fill="x", pady=(10, 0))
olcek_satiri = ttk.Frame(hizli_karti, style="KartIc.TFrame")
olcek_satiri.pack(fill="x", pady=(0, 6))
for olcek in HIZLI_DEGERLER:
    olcek_dugmeleri[olcek] = duz_dugme(
        olcek_satiri, olcek, lambda o=olcek: hizli_olcek_sec(o),
        ("Segoe UI", 9, "bold"), genislik=4, pady=2,
    )
    olcek_dugmeleri[olcek].pack(side="left", padx=(0, 4))
ttk.Label(olcek_satiri, text="Tıkla: Adet kadar ekler (boşsa 1)", style="Soluk.TLabel").pack(side="right")

hizli_izgara = ttk.Frame(hizli_karti, style="KartIc.TFrame")
hizli_izgara.pack(fill="x")
for sutun in range(HIZLI_SUTUN):
    hizli_izgara.columnconfigure(sutun, weight=1, uniform="hizli")
hizli_olcek_sec("kΩ")

# Sol Panel Orta - Envanter Tablosu (Kaydırma çubuklu)
tablo_karti = kart(sol, "Envanter")
tablo_karti.pack(fill="both", expand=True, pady=(10, 0))
tablo_cerceve = ttk.Frame(tablo_karti, style="KartIc.TFrame")
tablo_cerceve.pack(fill="both", expand=True)

tablo = ttk.Treeview(tablo_cerceve, columns=("deger", "adet", "renk", "sil"), show="headings", height=4)
for sutun, baslik, genislik in (("deger", "Değer", 68), ("adet", "Adet", 92),
                                ("renk", "Renk kodu", 204), ("sil", "", 44)):
    tablo.heading(sutun, text=baslik)
    tablo.column(sutun, width=genislik, anchor="center")

tablo_scroll = ttk.Scrollbar(tablo_cerceve, orient="vertical", command=tablo.yview)
tablo.configure(yscrollcommand=tablo_scroll.set)
tablo_scroll.pack(side="right", fill="y")
tablo.pack(side="left", fill="both", expand=True)

tablo.bind("<<TreeviewSelect>>", secim_degisti)
tablo.bind("<Delete>", secileni_sil)
tablo.bind("<Button-1>", tablo_tiklandi)
tablo.bind("<Motion>", tablo_fare)

# Sağ Panel - Metrikler
metrik_satiri = ttk.Frame(sag)
metrik_satiri.pack(fill="x", pady=(0, 10))
metrikler = {}
metrik_basliklari = ("Hedef", "Bulunan", "Sapma", "Direnç sayısı")
for i in range(len(metrik_basliklari)):
    baslik = metrik_basliklari[i]
    metrik_satiri.columnconfigure(i, weight=1, uniform="metrik")
    kutu = ttk.Frame(metrik_satiri, style="Kart.TFrame", padding=(14, 10))
    kutu.grid(row=0, column=i, sticky="ew", padx=4)
    ttk.Label(kutu, text=baslik.upper(), style="MetrikEtiket.TLabel").pack(anchor="w")
    metrikler[baslik] = ttk.Label(kutu, text="—", style="Metrik.TLabel")
    metrikler[baslik].pack(anchor="w", pady=(2, 0))

# Sağ Panel - Çözüm Seçenekleri
alternatif_cubugu = ttk.Frame(sag)
alternatif_cubugu.pack(fill="x", pady=(0, 10))
alternatif_cubugunu_kur([])

# Sağ Panel - Devre Şeması
sema_karti = kart(sag, "Devre şeması")
sema_karti.pack(fill="both", expand=True, padx=4)
sema = tk.Canvas(
    sema_karti, bg=TEMA["zemin"], highlightthickness=1,
    highlightbackground=TEMA["kenar"], highlightcolor=TEMA["kenar"],
)
yatay = ttk.Scrollbar(sema_karti, orient="horizontal", command=sema.xview)
dikey = ttk.Scrollbar(sema_karti, orient="vertical", command=sema.yview)
sema.configure(xscrollcommand=yatay.set, yscrollcommand=dikey.set)
yatay.pack(side="bottom", fill="x")
dikey.pack(side="right", fill="y")
sema.pack(fill="both", expand=True)
sema.bind("<Configure>", sema_boyutu_degisti)

# Sağ Panel - Kurulum Adımları (Kaydırma çubuklu)
adim_karti = kart(sag, "Kurulum adımları")
adim_karti.pack(fill="x", pady=(10, 0), padx=4)
adim_cerceve = ttk.Frame(adim_karti, style="KartIc.TFrame")
adim_cerceve.pack(fill="x")

adim_kutusu = tk.Text(
    adim_cerceve, height=7, font=("Consolas", 10), bg=TEMA["kart"], fg=TEMA["yazi"],
    insertbackground=TEMA["yazi"], selectbackground=TEMA["secili"],
    selectforeground=TEMA["secili_yazi"], relief="flat", highlightthickness=0,
    padx=4, pady=2, state="disabled",
)
adim_scroll = ttk.Scrollbar(adim_cerceve, orient="vertical", command=adim_kutusu.yview)
adim_kutusu.configure(yscrollcommand=adim_scroll.set)
adim_kutusu.tag_configure("kalin", font=("Consolas", 10, "bold"))
adim_kutusu.tag_configure("seri", foreground=TEMA["seri"], font=("Consolas", 10, "bold"))
adim_kutusu.tag_configure("paralel", foreground=TEMA["paralel"], font=("Consolas", 10, "bold"))
adim_scroll.pack(side="right", fill="y")
adim_kutusu.pack(side="left", fill="both", expand=True)

e_hedef.focus_set()
if __name__ == "__main__":
    pencere.mainloop()