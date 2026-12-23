# İzin, mahremiyet ve güvenli işleme

A1 yalnız güvenilen tek kullanıcılı Linux ortamı içindir. API ve Vite loopback üzerinde çalıştırılır. İnternete açılmamalıdır. Özel istek başlığı, Host ve Origin kontrolleri kimlik doğrulama sağlamaz. API dışından aynı kullanıcı yetkileriyle dizinleri değiştirebilen saldırgana karşı tam yalıtım yoktur.

A1 akış, boyut, disk, dizin, format, süre, örnekleme ve çıktı denetimlerini uygular. FFmpeg/FFprobe yalnız [fd protokolünü](https://ffmpeg.org/ffmpeg-protocols.html#fd) ve izinli demuxer listesini kullanır. Alt süreç için ayrı süreç grubu, ebeveyn ölünce sonlandırma, CPU süresi, adres alanı ve çıktı sınırı vardır. Bunlar işletim sistemi düzeyinde tam sandbox sağlamaz. Dosya ayrıştırıcı güvenlik yamalarını kurulumda denetleyin, yetkisiz bir sistem hesabı kullanın ve güvenilmeyen içeriği ayrı bir ortamda değerlendirin.

Aşağıdaki izin ve dağıtım kuralları uzun vadeli tasarımdır. A0 görev sözleşmesi ses referansı ve dudak uyumu için boş izin kimliğini reddeder. Kullanıcı doğrulama, izin deposu, silme ve medya izolasyonu henüz uygulanmadı. Tanılama yollarını internete açmayın.

## Ses ve yüz

- Her konuşmacı için kimden, hangi referans ve proje için, hangi dillerde, hangi kullanım, dağıtım ve süreyle izin alındığını kanıtıyla kaydet. Yetkiyi ve kimliği doğrula. Yüz düzenleme, ses klonlama, eğitim ve dışarı aktarma kapsamlarını ayrı tut. Projede film, müzik ve kayıt haklarını da kontrol et.
- Dosya yüklenmesi veya konuşmacı ayrımı kimlik ve rıza kanıtı sayılmaz. Eksik, belirsiz, süresi geçmiş ya da geri çekilmiş izinde klonlamayı durdur. Yetkilendirilmiş standart ses veya altyazı seçeneği sun. Çocuk ya da temsil yetkisi belirsizse özel değerlendirme olmadan işleme.
- Referans okunmadan, üretimden, önbellek kullanımından ve dışa aktarmadan önce proje, konuşmacı ve kapsamı tekrar denetle. İptalde sıradaki işleri durdur, çalışan işi iptal et ve ilgili önbelleği erişime kapat. Yetkili silme sürecini başlat. Önceden paylaşılmış kopyaların geri çağrılması garanti edilemez.
- Aldatıcı kimlik taklidini engelle. Yapay ses/yüz kullanımını görünür şekilde belirt, mevcut filigranları koru, yayın öncesi insan onayı al. Üretilen duygunun ve sözlerin doğruluğunu kontrol ettir.

## Veri yaşam döngüsü

Yerel işleme varsayılandır. Ses, yüz, metin, konuşmacı vektörü ve izin belgelerini hassas say. Eğitim, telemetri ve bulut aktarımı varsayılan olarak kapalı olmalı. Model indirme iznini medya gönderme izninden ayır. Her eklentinin ağ trafiğini ve telemetri ayarını test et. Erişim anahtarlarını gizli depoda tut.

Kullanıcı ve proje yetkilerini her istekte doğrula. Dosyaları web kökünden ayrı, en düşük yetki, disk şifreleme ve gerektiğinde TLS ile koru. Loglarda yalnız anonim iş kimliği, aşama, süre ve hata sınıfı bulunsun. İçerik, yol, erişim URL'si, model girdisi ve anahtar kaydetme. Geçici dosyaları hata ve iptalde de temizle. Proje saklama süresi ve yedeklerin sona erme tarihini kullanıcıya bildir. Silme tüm türev, önbellek, dizin, vektör ve yedek yaşam döngüsünü kapsasın. Mevzuat ve ülke özelindeki gereklilikler yayın öncesi ayrıca incelenmelidir.

## Medya sınırı

1. [OWASP dosya yükleme rehberi](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) doğrultusunda akış sırasında boyut sınırı uygula. Sunucu tarafında rastgele kimlik, güvenli özel dizin, format ve akış izin listesi kullan. Uzantı ve Content-Type tek başına yeterli değildir. Sembolik bağlantı, üst dizine geçiş, uzak URL, oynatma listesi ve iç içe arşivleri reddet.
2. FFprobe da güvenilmeyen giriş işler. Her iki aracı güncel tut, ağ ve diğer proje dosyalarından yalıtılmış düşük yetkili süreçte çalıştır. Komut dizisi, sabit argümanlar, stdin kapalı, [protokol izin listesi](https://ffmpeg.org/ffmpeg-protocols.html#Protocol-Options) ve yalnız işe özel bağlama kullan. Dosya protokolü tek başına dizin izolasyonu sağlamaz. Kullanıcıdan filtre veya shell metni alma.
3. Duvar saati, CPU, bellek, disk, akış sayısı, süre, kare/piksel, kanal ve örnekleme sınırlarını iş öncesi ve çalışırken uygula. Hata çıktısını sınırla. Süre aşımında alt süreçleri de durdur. Çıkış akışlarını ve zamanları doğrula, gereksiz kişisel metaveriyi çıkar.
4. Model kimliği, sabit revizyon, kaynak, lisans ve SHA-256 doğrula. [Pickle riskleri](https://huggingface.co/docs/hub/en/security-pickle) nedeniyle güvenilmeyen kontrol noktalarını yükleme. Güvenli tensör biçimlerini tercih et. Uzak kod çalıştırmayı kapalı tut. İmzalı dağıtım ve bağımlılık denetimi olmadan dışa açma.
