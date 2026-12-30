# Heybe

Wikipedia, Wikimedia Commons, Google Translate, TDK Güncel Türkçe Sözlük ve Wiktionary'yi tek ekranda birleştiren sade bir araştırma ve sözlük aracı.

Arayüz tek bir `index.html` dosyasından oluşur; yerel sunucu (`server.py`) yalnızca Python standart kütüphanesini kullanır, ek paket veya derleme adımı gerektirmez.

**Canlı sürüm:** [yontha.tr/heybe](https://yontha.tr/heybe/)  
*(GitHub Pages statik yayın yaptığı için canlı sürümde TDK sonuçları doğrudan çekilmez; TDK sekmesinde bir kelime arandığında Vikisözlük (TR) önizlemesi ile birlikte TDK, Nişanyan Sözlük, Nişanyan Adlar, TDK Özel Sözlükler, Vikisözlük ve Wiktionary bağlantıları sunulur. Doğrudan TDK GTS sonuçları ve özetleri için `server.py` ile yerelde çalıştırılabilir.)*

## Bölümler

| Bölüm | Kısayol | Kaynak | Özellikler |
| :--- | :--- | :--- | :--- |
| **Ara** | `Alt+1` | Wikipedia (`tr`, `en`, `de`) | Canlı arama önerileri, açıklamalı sonuç kartları, katlanabilir başlıklar, giriş metnini tek tıkla çeviriye gönderme |
| **Resim** | `Alt+2` | Wikimedia Commons | Türkçe sorguyu İngilizceye çevirerek görsel arama (orijinal kelimeyle tekrar arama seçeneği), lazy loading ve klavye destekli lightbox |
| **Çeviri** | `Alt+3` | Google Translate (`tr`, `en`, `de`) | Dil değiştirme (`⇄`), kopyalama ve sesli okuma (`speechSynthesis`), tanımlar, örnek cümleler, tek kelimede Wiktionary biçimleri (ilk 1500 karakter) |
| **TDK** | `Alt+4` | TDK GTS (`/api/tdk`) · Vikisözlük (TR) · dış bağlantılar | Canlı öneriler; yerelde anlamlar, örnek alıntılar, birleşik kelimeler ve atasözleri; statik yayında Vikisözlük önizlemesi ve diğer sözlük kaynaklarına yeni sekmede geçiş |
| **Köken** | `Alt+5` | Wiktionary (`en`, `tr`) + yerelde TDK | Canlı öneriler, kaynak dil rozetleri, köken zinciri/ağacı, Arapça kök, IPA/sesli telaffuz, türev ve ilgili kelimeler, çekim tabloları, rastgele kelime |
| **Adlar** | `Alt+6` | Wiktionary (`en`, `tr`) + yerelde TDK | Canlı öneriler, cinsiyet rozeti (`Erkek`, `Kadın`, `Uniseks`), köken ve anlam, benzer adlar, Wikipedia'da adı taşıyanlar, cinsiyet filtreli rastgele ad |

## Arayüz ve kullanım

- **Ortak tema desteği:** `Otomatik`, `Açık`, `Karanlık`, `Catppuccin`, `Rosé` ve `Amber` temalarını destekler. Varsayılan olarak sistem temasını izler; seçim `localStorage` (`yontha-theme`) üzerinden `yontha.tr` ile ortak hatırlanır.
- **Kapanabilir panel ve mobil uyum:** Sağ panel daraltılabilir; kapalıyken içerik ortalanır, sol üstte `Heybe` başlığı ve sağ üstte tema ile panel açma düğmeleri görünür. Dar ekranlarda üstte yapışkan tekil gezinme çubuğuna dönüşür.
- **Başa dön ve temizle:** `Heybe` başlığına tıklamak arama geçmişini siler, seçicileri sıfırlar ve varsayılan `Ara` görünümüne döner.
- **URL hash, paylaşım ve geçmiş:** Aramalar `#koken/çikolata`, `#adlar/Gökçe` gibi hash adresleriyle tutulur; tarayıcının geri/ileri tuşları ve **Bağlantıyı kopyala** düğmesi çalışır. Son aramalar yalnızca tarayıcıda saklanır.
- **Sekmeler arası geçiş:** Sonuçların altındaki düğmelerle aynı kelimeyi tek tıkla `TDK`, `Köken`, `Adlar` veya `Wikipedia` sekmesinde açabilirsin.
- **Klavye kısayolları:** `/` arama kutusuna odaklanır, `Alt+1–6` bölüm değiştirir, `Ctrl+Enter` çevirir, `Esc` odaktan/lightbox'tan çıkar, ok tuşları öneriler ve görseller arasında gezer.

## Kurulum ve çalıştırma

Gereksinim: **Python 3** (ek kütüphane yok).

```bash
git clone [https://github.com/yontha/heybe.git](https://github.com/yontha/heybe.git)
cd heybe
python3 server.py
```

Tarayıcıda `http://127.0.0.1:8765` adresini aç.

### Sunucu seçenekleri

```bash
# Yerel ağdaki diğer cihazlardan erişmek ve farklı port kullanmak için
python3 server.py --host 0.0.0.0 --port 8080

# PORT ortam değişkeni ile
PORT=9000 python3 server.py
```

### Yerel uçlar

- `GET /` (ve `GET /index.html`) — `index.html` arayüzünü `Cache-Control: no-cache` başlığıyla sunar.
- `GET /api/tdk?q=<kelime>` — TDK Güncel Türkçe Sözlük aracısı. En fazla 120 karakterlik sorguları kabul eder; iş parçacığı güvenli **LRU + TTL önbellek** (256 kayıt, 1 saat) kullanır ve `X-Cache: HIT | MISS` başlığı döndürür.
- `GET /api/health` — Sunucu durumunu ve önbellekteki kayıt sayısını JSON olarak döndürür.

## Proje yapısı

```text
heybe/
├── index.html   # Tek dosyalı arayüz (HTML, CSS, JS)
├── server.py    # Ek paketsiz Python yerel sunucu ve /api/tdk aracısı
├── README.md
└── .gitignore
```

## Veri kaynakları ve notlar

- **Wikipedia, Wikimedia Commons ve Wiktionary:** Açık lisanslı (CC BY-SA 4.0) MediaWiki API'leri üzerinden doğrudan tarayıcıdan sorgulanır.
- **Nişanyan Sözlük ve Nişanyan Adlar:** Veri kazıma veya yeniden yayımlama yapılmaz; ilgili maddelere (tarihçeli ilk tespit kayıtları, il dağılımı ve doğum grafikleri için) yalnızca doğrudan dış bağlantı verilir.
- **TDK GTS ve Google Translate (`client=gtx`):** Resmî/belgelenmiş API'ler değildir; hizmet değişiklikleri veya hız sınırlarından etkilenebilirler.
- **Özel sözlükler:** TDK'nın `ozel.sozluk.gov.tr` tarafı tarayıcı dışı istekleri engellediği için yalnızca dış bağlantı olarak eklenmiştir.
