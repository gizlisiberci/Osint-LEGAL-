#!/usr/bin/env python3
"""Kırmızı OSINT: yalnızca herkese açık bilgileri sorgular. Ek kütüphane gerekmez."""
import ipaddress
import json
import math
import os
import random
import re
import shutil
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime

KIRMIZI, KALIN, SIFIR = "\033[91m", "\033[1m", "\033[0m"
rapor = []


def palyaco(kare):
    """0 ve 1'lerden 🤡. Her 6 karede bir göz kırpar."""
    satirlar = []
    for y in range(-7, 8):
        satir = ""
        for x in range(-18, 19):
            u = x / 2
            yuz = u * u + y * y <= 42
            sac = (abs(u) - 7) ** 2 + (y + 2) ** 2 <= 6
            goz_ = (abs(u) - 2.5) ** 2 + (y + 2) ** 2 <= (0.3 if kare % 6 == 5 else 1.6)
            burun = u * u + (y - 0.5) ** 2 <= 2
            agiz = 2 <= y <= 4 and 9 <= u * u + (y - 0.5) ** 2 <= 17
            if burun:
                satir += "@"
            elif goz_ or agiz:
                satir += " "
            else:
                satir += random.choice("01") if yuz or sac else " "
        satirlar.append(satir)
    return satirlar


_dur, _is = threading.Event(), None


def _dondur():
    kare = 0
    while True:
        cizim = palyaco(kare) + ["      OSINT taraması yapılıyor..."]
        print(f"{KIRMIZI}{KALIN}" + "\n".join(cizim) + SIFIR, flush=True)
        bitti = _dur.wait(0.2)
        print(f"\033[{len(cizim)}A\033[J", end="", flush=True)  # sil
        kare += 1
        if bitti and kare >= 8:
            return
        if bitti:
            time.sleep(0.2)


def baslat():
    global _is
    if _is is None:
        _dur.clear()
        _is = threading.Thread(target=_dondur, daemon=True)
        _is.start()


def durdur():
    global _is
    if _is:
        _dur.set()
        _is.join()
        _is = None


def yaz(metin=""):
    durdur()
    print(f"{KIRMIZI}{KALIN}{metin}{SIFIR}")


def sor(metin):
    return input(f"{KIRMIZI}{KALIN}{metin}: {SIFIR}").strip()


def istek(url, veri=None):
    """(HTTP kodu, metin) döndürür. Bağlantı yoksa kod 0 olur."""
    baslat()
    basliklar = {"User-Agent": "KirmiziOSINT/1.0", "Content-Type": "application/json"}
    govde = json.dumps(veri).encode() if veri else None
    try:
        with urllib.request.urlopen(
                urllib.request.Request(url, govde, basliklar), timeout=10) as r:
            return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, ""
    except (urllib.error.URLError, OSError):
        return 0, ""


def json_al(url, veri=None):
    kod, metin = istek(url, veri)
    if kod != 200:
        yaz(f"  Sorgu başarısız (kod {kod}). Kod 0: internet yok, 429: çok fazla istek.")
        return None
    try:
        return json.loads(metin)
    except ValueError:
        yaz("  Sunucudan beklenmeyen yanıt geldi.")
        return None


def goster(baslik, bilgiler):
    yaz(f"\n=== {baslik} ===")
    for anahtar, deger in bilgiler.items():
        yaz(f"  {anahtar:<18} {deger}")
    rapor.append({"baslik": baslik, "zaman": datetime.now().isoformat(timespec="seconds"),
                  "bilgiler": bilgiler})


def kullanici_adi():
    ad = sor("Kullanıcı adı").lstrip("@")
    if re.fullmatch(r"[A-Za-z0-9_.-]{1,40}", ad):
        return ad
    yaz("  Geçersiz kullanıcı adı.")
    return None


def roblox():
    ad = kullanici_adi()
    if not ad:
        return
    sonuc = json_al("https://users.roblox.com/v1/usernames/users",
                    {"usernames": [ad], "excludeBannedUsers": False})
    if sonuc is None:
        return
    if not sonuc.get("data"):
        yaz("  Roblox kullanıcısı bulunamadı.")
        return
    uid = sonuc["data"][0]["id"]
    detay = json_al(f"https://users.roblox.com/v1/users/{uid}")
    if not detay:
        return
    bilgiler = {
        "ID": uid,
        "Ad": detay.get("name"),
        "Görünen ad": detay.get("displayName"),
        "Kayıt tarihi": str(detay.get("created", ""))[:10],
        "Yasaklı": "Evet" if detay.get("isBanned") else "Hayır",
        "Açıklama": (detay.get("description") or "-")[:200],
        "Profil": f"https://www.roblox.com/users/{uid}/profile",
    }
    for etiket, yol in (("Arkadaş", "friends"), ("Takipçi", "followers"),
                        ("Takip edilen", "followings")):
        s = json_al(f"https://friends.roblox.com/v1/users/{uid}/{yol}/count")
        bilgiler[etiket] = s.get("count") if s else "-"
    fav = json_al(f"https://games.roblox.com/v2/users/{uid}/favorite/games?limit=50")
    if fav:
        adlar = [o.get("name", "?") for o in fav.get("data", [])]
        bilgiler["Favoriler (ilk 50)"] = ", ".join(adlar) or "yok / gizli"
    grup = json_al(f"https://groups.roblox.com/v2/users/{uid}/groups/roles")
    if grup:
        adlar = [g["group"]["name"] for g in grup.get("data", [])]
        bilgiler["Gruplar"] = ", ".join(adlar) or "yok"
    goster("Roblox", bilgiler)


def sayfa_verisi(url):
    """TikTok sayfasındaki herkese açık gömülü JSON'u okur."""
    kod, metin = istek(url)
    m = re.search(r'id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>',
                  metin, re.S)
    try:
        return json.loads(m.group(1))["__DEFAULT_SCOPE__"] if kod == 200 and m else {}
    except (ValueError, KeyError):
        return {}


def tarih(zaman):
    return f"{datetime.fromtimestamp(int(zaman)):%Y-%m-%d %H:%M}" if zaman else "-"


def tiktok():
    ad = kullanici_adi()
    if not ad:
        return
    profil = f"https://www.tiktok.com/@{ad}"
    bilgi = sayfa_verisi(profil).get("webapp.user-detail", {}).get("userInfo", {})
    u, st = bilgi.get("user"), bilgi.get("stats", {})
    if not u:
        yaz(f"  TikTok veri vermedi. Elle kontrol et: {profil}")
        return
    goster("TikTok", {
        "Görünen ad": u.get("nickname", "-"),
        "Oluşturulma": tarih(u.get("createTime")),
        "Takipçi": st.get("followerCount", "-"),
        "Takip edilen": st.get("followingCount", "-"),
        "Beğeni": st.get("heartCount", "-"),
        "Video": st.get("videoCount", "-"),
        "Profil": profil,
    })


def tiktok_video():
    url = sor("TikTok video linki")
    m = re.match(r"https://(www\.)?tiktok\.com/@[\w.-]+/video/(\d{15,20})", url)
    if not m:
        yaz("  Tam video linkini yapıştır (.../@ad/video/123...).")
        return
    detay = sayfa_verisi(m.group(0)).get("webapp.video-detail", {})
    st = detay.get("itemInfo", {}).get("itemStruct", {}).get("stats", {})
    goster("TikTok videosu", {
        "Yüklenme": tarih(int(m.group(2)) >> 32),
        "Repost": st.get("repostCount", "alınamadı"),
        "Paylaşım": st.get("shareCount", "alınamadı"),
        "İzlenme": st.get("playCount", "alınamadı"),
    })


def instagram():
    # Instagram girişsiz otomatik sorguya izin vermiyor; profil tarayıcıda açılır.
    ad = kullanici_adi()
    if ad:
        profil = f"https://www.instagram.com/{ad}/"
        goster("Instagram", {"Profil": profil, "Durum": "Tarayıcıda elle kontrol et"})
        webbrowser.open(profil)


def github():
    ad = kullanici_adi()
    if not ad:
        return
    s = json_al(f"https://api.github.com/users/{ad}")
    if s:
        alanlar = {"Ad": "name", "Hakkında": "bio", "Konum": "location",
                   "Repo": "public_repos", "Takipçi": "followers",
                   "Kayıt tarihi": "created_at", "Profil": "html_url"}
        goster("GitHub", {k: s.get(v) or "-" for k, v in alanlar.items()})


def tarama():
    ad = kullanici_adi()
    if not ad:
        return
    siteler = {"GitHub": "https://github.com/{}", "GitLab": "https://gitlab.com/{}",
               "Dev.to": "https://dev.to/{}", "Keybase": "https://keybase.io/{}"}
    sonuc = {}
    for site, kalip in siteler.items():
        url = kalip.format(ad)
        kod, _ = istek(url)
        sonuc[site] = url if kod == 200 else "yok" if kod == 404 else f"belirsiz ({kod})"
    goster("Kullanıcı adı taraması (aynı kişi olmayabilir)", sonuc)


def alan_adi():
    alan = sor("Alan adı (ör. example.com)").lower()
    if not re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", alan):
        yaz("  Geçersiz alan adı.")
        return
    try:
        ipler = sorted({k[4][0] for k in socket.getaddrinfo(alan, None)})
    except OSError:
        ipler = []
    bilgiler = {"IP adresleri": ", ".join(ipler) or "çözülemedi"}
    s = json_al(f"https://rdap.org/domain/{alan}")
    if s:
        for olay in s.get("events", []):
            bilgiler[olay.get("eventAction", "olay")] = olay.get("eventDate", "")[:10]
    goster(f"Alan adı: {alan}", bilgiler)


def alan_sor():
    alan = sor("Alan adı (ör. example.com)").lower()
    if re.fullmatch(r"([a-z0-9-]+\.)+[a-z]{2,}", alan):
        return alan
    yaz("  Geçersiz alan adı.")
    return None


def ip_bilgisi():
    try:
        ip = ipaddress.ip_address(sor("IP adresi"))
    except ValueError:
        yaz("  Geçersiz IP.")
        return
    s = json_al(f"https://rdap.org/ip/{ip}")
    if s:
        goster("IP kaydı", {k: s.get(k, "-") for k in
                            ("name", "country", "startAddress", "endAddress")})


def dns_kayitlari():
    alan = alan_sor()
    if not alan:
        return
    sonuc = {}
    for tur in ("A", "AAAA", "MX", "NS", "TXT"):
        s = json_al(f"https://dns.google/resolve?name={alan}&type={tur}")
        if s:
            sonuc[tur] = ", ".join(k["data"] for k in s.get("Answer", [])) or "-"
    goster("DNS kayıtları", sonuc)


def alt_alanlar():
    alan = alan_sor()
    if not alan:
        return
    s = json_al(f"https://crt.sh/?q=%25.{alan}&output=json")
    if s is not None:
        adlar = sorted({a for k in s for a in k["name_value"].split("\n")})[:40]
        goster("Sertifikalardaki alt alanlar", {str(i): a for i, a in enumerate(adlar, 1)})


def arsiv():
    alan = alan_sor()
    if not alan:
        return
    s = json_al(f"https://archive.org/wayback/available?url={alan}")
    if s is not None:
        k = s.get("archived_snapshots", {}).get("closest", {})
        goster("Web arşivi", {"Tarih": k.get("timestamp", "-"), "Link": k.get("url", "yok")})


def hackernews():
    ad = kullanici_adi()
    if not ad:
        return
    s = json_al(f"https://hacker-news.firebaseio.com/v0/user/{ad}.json")
    if s:
        goster("Hacker News", {"Ad": s.get("id"), "Karma": s.get("karma"),
                               "Kayıt": tarih(s.get("created"))})
    else:
        yaz("  Kullanıcı bulunamadı.")


def minecraft():
    ad = kullanici_adi()
    if not ad:
        return
    s = json_al(f"https://api.mojang.com/users/profiles/minecraft/{ad}")
    if s:
        goster("Minecraft", {"Ad": s.get("name"), "UUID": s.get("id")})


def kaydet():
    if not rapor:
        yaz("  Kaydedilecek sonuç yok.")
        return
    dosya = f"rapor_{datetime.now():%Y%m%d_%H%M%S}.json"
    with open(dosya, "w", encoding="utf-8") as f:
        json.dump(rapor, f, ensure_ascii=False, indent=2)
    yaz(f"  Kaydedildi: {os.path.abspath(dosya)}")


MENU = {"1": ("Roblox", roblox), "2": ("TikTok", tiktok), "3": ("Instagram", instagram),
        "4": ("GitHub", github), "5": ("Kullanıcı adı taraması", tarama),
        "6": ("Alan adı bilgisi", alan_adi), "7": ("Raporu kaydet", kaydet),
        "8": ("TikTok video bilgisi", tiktok_video),
        "9": ("IP bilgisi", ip_bilgisi), "10": ("DNS kayıtları", dns_kayitlari),
        "11": ("Alt alan adları", alt_alanlar), "12": ("Web arşivi", arsiv),
        "13": ("Hacker News", hackernews), "14": ("Minecraft", minecraft)}


def goz(aciklik, aci=0.0, bak=0):
    """Fotoğraftaki gibi ASCII göz. aci: dönme açısı (radyan)."""
    satirlar = []
    c, sn = math.cos(aci), math.sin(aci)
    for sy in range(-11, 12):
        satir = ""
        for sx in range(-32, 33):
            # ekran noktasını döndür (karakterler eninin iki katı boyunda)
            x, y = sx * c + 2 * sy * sn, -sx * sn + 2 * sy * c
            kapak = 16 * aciklik * max(0, 1 - (x / 30) ** 2)
            r = math.hypot(x - bak, y)  # bak: göz bebeğinin kayması
            if abs(x) <= 30 and abs(y) <= kapak:
                if r < 5:
                    h = " "  # göz bebeği
                elif r < 11:
                    h = random.choice("@8&B#MW%")
                else:
                    h = random.choice("xrjft/|()1{}[]?-_+~<>i!lI")
            elif abs(x) <= 30 and abs(y) <= kapak + 1.5:
                h = random.choice("0OQLCJUYXzcvunx") if aciklik else "="
            else:
                dis = (x / 33) ** 2 + (y / 22) ** 2
                h = random.choice(".:'") if dis < 1 and random.random() < 0.12 else " "
            satir += h
        satirlar.append(satir)
    return satirlar


def ortala(satirlar, temizle=True):
    """Satırları terminalin ortasına kalın kırmızı yazar."""
    en, boy = shutil.get_terminal_size()
    genislik = max(len(x) for x in satirlar)
    bosluk = " " * max(0, (en - genislik) // 2)
    ust = "\n" * max(0, (boy - len(satirlar)) // 2)
    bas = "\033[H\033[2J" if temizle else ""
    govde = "\n".join(bosluk + x for x in satirlar)
    print(f"{bas}{ust}{KIRMIZI}{KALIN}{govde}{SIFIR}", flush=True)


def acilis():
    for i in range(37):  # iki hızlı tur
        ortala(goz(1.0, i * math.pi / 9))
        time.sleep(0.02)
    for bak in (0, -5, -10, -13, -13, -10, -5, 0, 5, 10, 13, 13, 10, 5, 0):
        ortala(goz(1.0, 0, bak))
        time.sleep(0.09)
    for aciklik in (0.75, 0.5, 0.25, 0.0):
        ortala(goz(aciklik))
        time.sleep(0.15)
    metin = "*KORSAN HUB'A HOŞ GELDİNİZ*"
    en, boy = shutil.get_terminal_size()
    print("\033[H\033[2J" + "\n" * (boy // 2) + " " * max(0, (en - len(metin)) // 2), end="")
    for harf in metin:
        print(f"{KIRMIZI}{KALIN}{harf}{SIFIR}", end="", flush=True)
        time.sleep(0.07)
    time.sleep(1.5)
    print("\033[H\033[2J", end="")


def main():
    os.system("")  # Windows terminalinde renkleri açar
    acilis()
    while True:
        yaz(f"\n{KALIN}╔══════ KORSAN HUB ══════╗")
        for no, (isim, _) in MENU.items():
            yaz(f"  [{no}] {isim}")
        yaz("  [0] Çıkış")
        try:
            secim = sor("Seçim")
            if secim == "0":
                break
            if secim in MENU:
                MENU[secim][1]()
            else:
                yaz("  Geçersiz seçim.")
        except (KeyboardInterrupt, EOFError):
            break
    yaz("\nGörüşürüz.")


if __name__ == "__main__":
    main()
