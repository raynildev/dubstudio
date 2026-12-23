# A0–A9 uygulama yol haritası

Bu belge bir öneridir. A1 yerel medya altyapısı için [kabul raporuna](a1-report.md) bakın. A2 başlatılmadı. Her aşamanın sonundaki inceleme, başarısızlıkları ve ölçüm ortamını da kapsar.

| Aşama | Kapsam | Kabul kanıtı |
|---|---|---|
| A0 | Temel yapı, sözleşme, sistem görünümü, araştırma ve CI | [Durum raporu](a0-report.md), ayrı çevrimdışı ve engellenmiş kontroller |
| A1 | Güvenli yerel medya alımı, FFprobe, ses türevi, SQLite iş birimleri | Geçerli örnek girişte süre ve örnek sayısı, bozuk girdide güvenli hata, süreç kesilince sağlam birimleri tekrar kullanma |
| A2 | CPU tabanlı ASR ve dil algılama, zamanlı metin, altyazı | İzinli TR/AR/EN örneklerinde WER/CER, dil hataları, sessizlik ve uzun kayıtta sınır testleri |
| A3 | Konuşmacı, kaynak ayrımı ve hizalama | Örtüşme dahil DER, kelime zaman hatası, müzik sızıntısı ve insan düzeltmesi |
| A4 | Bağlam, sözlük, çeviri ve birden çok hedef | Altı dil yönünde insan değerlendirmesi ve hedefler arası önbellek yalıtımı |
| A5 | İzin deposu, hazır ses ve izinli referansla sentez | Süresi geçen/iptal edilen iznin engellenmesi, dinlenebilirlik, konuşmacı ve duygu puanları |
| A6 | Süre, miks, kodlama, uzun işlerde toparlanma | Senkron kayması, LUFS, true peak, oynatılabilir çıktı ve çökme testleri |
| A7 | Dalga biçimi, çok kanallı zaman çizelgesi, sürümleme ve toplu işler | Böl/birleştir, geri al, yalnız bağımlı parçaları yenile, erişilebilir klavye kontrolleri |
| A8 | İsteğe bağlı dudak uyumu, GPU ve yerel optimizasyon | Ayrı yüz izni, orijinale dönüş, bozuk kare ve süre ölçümleri, bellek eşiği |
| A9 | Web, Windows, Linux, macOS, Android ve iOS doğrulaması, self-hosted dağıtım | Cihaz/işletim sistemi matrisi, Docker profilleri, çevrimdışı çalışma, yetkilendirme, silme, yedekten geri yükleme ve lisans denetimi |

## A1 için başlangıç planı

1. Önce A0'ın açık doğrulamalarını kapat. Bağımlılıkları izole ortamda çöz, HTTP ve arayüzü gerçek yerel bağlantıyla test et. GitHub yetkisi, sahibin onayladığı public görünürlük ve CI sonucunu doğrula.
2. Ayrı geliştirme ortamında sabit, yamalı FFmpeg/FFprobe ikilisi ve uygulanabilir SQLite sürümü seç. [SQLite değişiklik kaydında](https://www.sqlite.org/changes.html) WAL düzeltmelerini denetle. VDS'deki başka projelerin ikililerini ve veritabanlarını kullanma.
3. Tek kullanıcı için özel proje alanı ve yalnız yerel girdi ekle. [Medya güvenliği](safety.md) sınırlarını uygulayıp biçim, akış, dil, süre, örnekleme ve zaman tabanını kaydet. Dosyaları yayınlama.
4. İlk kalıcı aşamalar inceleme ve deterministik PCM üretimi olsun. SHA-256, atomik çıktı, kira ve durum kayıtlarını ekle. Yeni işçiyi başlangıçta tek eşzamanlı işle sınırla.
5. Geçici test dizininde matematiksel ton, sessizlik ve bozuk dosyayla süre, iş kesintisi, yeniden başlatma, iptal, yetersiz disk, yol kaçışı ve beklenmedik ağ erişimi testleri yap. Kaynak değişince yalnız bağımlı çıktıları geçersiz kıl. Önceki projelerin servis ve portlarını değiştirmeden tepe RSS, disk ve süreyi raporla.

A1'de ses klonlama veya model indirme gerekmiyor. Public yayın herhangi bir aşamanın otomatik sonucu değildir.
