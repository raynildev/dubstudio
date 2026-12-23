# DubStudio A1 · Core Processing Foundation

23 Aralık 2026 · Yerel kabul raporu

## 1. Executive Summary

A1, izinli bir kaydı yerel projeye alır, akışlarını inceler ve ayrı bir CPU worker ile analiz WAV'ı üretir. VDS üzerinde 51 test geçti. Üçüncü checkpoint'te sonlandırılan gerçek worker'ın işi ikinci süreçte tamamlandı. İlk üç checkpoint değişmedi. Bu sürümde dublaj modeli veya uzak hesaplama çalıştırılmadı.

## 2. Initial State

- Başlangıçta temiz main ve GitHub main aynı `1b2a2ed71a4da810aa01143f1635161bc47b5ac6` commit'indeydi. Public bağımsız depo, doğrulanmış raynildev hesabı ve önceki başarılı CI kaydı kontrol edildi.
- Ubuntu 24.04.5 LTS, 4 mantıksal CPU, 7,76 GiB RAM, CPU profili, görünür CUDA aygıtı yok. Python 3.12.3, SQLite 3.45.1, FastAPI 0.128.0, Uvicorn 0.40.0 ve Node 24.23.0 kullanıldı.
- Mevcut FFmpeg ve FFprobe 6.1.1-3ubuntu5 çalıştı. Ayrı bir sistem paketi veya yeni Python/npm bağımlılığı eklenmedi. Ön kontrol 22 Python, 3 Node ve 5 canlı test ile TypeScript ve Vite derlemesini kapsadı. 30 test geçti.
- [A0](a0-report.md), [A0.1](a0.1-report.md) ve [A0.2](a0.2-report.md) geçmişi korundu. [Yol haritası](roadmap.md) ile önemli kapsam çelişkisi bulunmadı.

## 3. Implemented Components

| İşlev | Uygulama |
|---|---|
| Akış alımı, proje ve görev API'si | [studio.py](../apps/api/studio.py), [models.py](../apps/api/models.py) |
| Depolama, doğrulama, dönüşüm | [storage.py](../packages/engine/storage.py), [media.py](../packages/engine/media.py), [limit_exec.py](../packages/engine/limit_exec.py) |
| SQLite ve kuyruk | [schema.sql](../packages/engine/schema.sql), [repository.py](../packages/engine/repository.py) |
| Worker, işlem sağlayıcısı | [worker.py](../packages/engine/worker.py), [providers.py](../packages/engine/providers.py) |
| Kullanıcı arayüzü | [Workspace.tsx](../apps/web/src/Workspace.tsx), [studio.ts](../apps/web/src/studio.ts), [main.tsx](../apps/web/src/main.tsx) |

## 4. Architecture Decisions

API ve worker yalnız yerel dosya sistemi ve SQLite paylaşır. Uvicorn kapanınca kuyruk saklanır. Broker veya Docker gerekmiyor. Worker ayrı komutla başlar. [README](../README.md) kurulum ve çalıştırma adımlarını içerir. Veri erişimi Repository içinde tutuldu. PostgreSQL geçişi ileride bu katmanda yeni bir bağlantı, migration ve sahiplenme uygulaması gerektirir.

[Sağlayıcı sözleşmesi](../packages/engine/providers.py) yetenekleri, gönderimi, durumu, iptali ve artifact bilgisini kapsar. İş sonucu hata kodunu ve güvenli mesajı taşır. local_cpu kullanılabilir. local_gpu ve remote_gpu için HTTP 501 ve NOT_IMPLEMENTED döner. Kaggle yalnız ayrı araştırma alanıdır. A1'de CLI çağrısı, notebook değişikliği, GPU oturumu ve model indirmesi yapılmadı.

## 5. Database Schema

Varsayılan özel kök `storage/`, veritabanı `studio.sqlite3`. Proje altında source, work, temp ve artifacts ayrıdır. Kaynak adı sunucunun verdiği kimlikten oluşur. İkinci yükleme aynı kaynağı değiştiremez. Proje başına tek kaynak vardır.

| Tablo | Görevi |
|---|---|
| projects | Kimlik, ad ve zamanlar. Durum kaynaktan ve son güncellenen görevden türetilir. |
| media_assets | Biricik proje bağlantısı, uzantı, boyut, SHA-256 ve FFprobe manifesti |
| jobs | Tür, durum, ilerleme, adım, zamanlar, deneme bütçesi, sahiplik ve güvenli hata |
| job_attempts | Her sahiplenme için ayrı kayıt ve sonuç |
| job_events | Durum geçişleri ve adım olayları |
| checkpoints | İş ve adım başına sürümlü girdi özeti, çıktı özeti, varsa artifact ve tamamlanma zamanı |
| artifacts | İş ve rol başına doğrulanmış özel WAV manifesti |
| workers | Görev olmasa da canlılık ve sona erme zamanı |

SQLite user_version 0 → 1 işlemi transaction içinde yürür. Bilinmeyen sürüm reddedilir. Açılışta quick_check ve foreign_key_check çalışır. WAL, foreign_keys, synchronous FULL ve 5000 ms busy timeout test edildi. [Mimarideki](architecture.md) bağlantı kilidi yerel SQLite sürümündeki WAL sıfırlama düzeltmesinin durumu kesinleşmediği için eklenmiştir. Harici eşzamanlı veritabanı yazarı desteklenmez.

## 6. Job State Machine

| Kaynak | İzinli hedefler |
|---|---|
| QUEUED | RUNNING, CANCELLED |
| RUNNING | SUCCEEDED, FAILED, QUEUED, CANCEL_REQUESTED |
| CANCEL_REQUESTED | CANCELLED |
| FAILED | QUEUED, açık yeniden deneme isteğiyle |
| CANCELLED, SUCCEEDED | Terminal durumlar |

Geçişler [transition](../packages/engine/repository.py) ile tek noktada doğrulanır. Atomic claim, BEGIN IMMEDIATE içinde çalışan sayısını ve uygunluk zamanını kontrol eder. Aktif işler için proje başına tek kayıt kısıtı vardır. Sahiplik tokenı API'ye çıkmaz. Süresi geçmiş token ile checkpoint veya sonuç kabul edilmez.

## 7. Worker Architecture

Worker her seferinde bir görev yürütür. Birden fazla süreç başlatılırsa ortak aktif iş sınırı uygulanır. Uzun medya çağrılarında ve SHA-256 taramalarında lease yenilenir. SIGTERM ve SIGINT kontrollü kapanış ister. Geçici hatalar için bekleme 1, 2, 4 saniye şeklinde artar ve 60 saniyede sınırlanır. Varsayılan üç deneme bittiğinde FAILED oluşur. Manuel retry aynı iş kimliği ve geçmişle yeni deneme bütçesi açar. Kalıcı medya hataları kendiliğinden yinelenmez.

Aşağıdaki değerler [Settings](../packages/engine/storage.py) içinde tanımlanır. API ve worker aynı yapılandırmayla çalışmalıdır. Sayısal ayarlar tam sayıdır.

| Ortam değişkeni | Varsayılan | İşlev |
|---|---:|---|
| DUBSTUDIO_ROOT | storage | Depo altında özel yerel dizin |
| DUBSTUDIO_UPLOAD_BYTES | 1073741824 | 1 GiB kaynak sınırı |
| DUBSTUDIO_OUTPUT_BYTES | 3221225472 | Tek çıktı için 3 GiB |
| DUBSTUDIO_RESERVE_BYTES | 10737418240 | 10 GiB disk rezervi |
| DUBSTUDIO_TIMEOUT | 1800 | Yükleme ve her dönüşüm için saniye |
| DUBSTUDIO_PROBE_TIMEOUT | 20 | İnceleme için saniye |
| DUBSTUDIO_THREADS | 2 | FFmpeg thread ayarı |
| DUBSTUDIO_CONCURRENCY | 1 | Aynı anda işlenebilir görev sayısı |
| DUBSTUDIO_LEASE | 30 | Sahiplik süresi, saniye |
| DUBSTUDIO_ATTEMPTS | 3 | Otomatik deneme bütçesi |

## 8. Checkpoint & Recovery

Her işte validate → metadata → extract → prepare → verify sırası kullanılır. İşçi kaynak özetini yeniden hesaplar. Checkpoint eşlemesi proje, pcm-v1 işlem sürümü, adım ve önceki içeriğin SHA-256 değeriyle yapılır. Parametre değiştiğinde sürüm yükseltilmelidir. Yeniden başlatmada dosya özetleri de kontrol edilir. İlk geçersiz adımdan itibaren kayıtlar yeniden üretilir.

Çıktı özel bir geçici dosyaya yazılır. Doğrulama ve fsync sonrasında aynı dosya sisteminde üzerine yazmayı reddeden atomik hard link ile yayımlanır. Geçici ad kaldırılır ve dizinler senkronize edilir. Manifest ve checkpoint aynı SQLite işlemiyle kaydedilir. Son doğrulama ve SUCCEEDED tek transaction içindedir.

[Kesinti testi](../tests/test_processing.py) üçüncü checkpoint'ten sonra ilk worker sürecini SIGKILL ile durdurdu. Etkin lease sırasında ikinci sahiplenme reddedildi. İki saniyelik test lease'i sona erince yeni süreç prepare ve verify adımlarını çalıştırdı. İlk üç kayıt birebir aynı kaldı. İki deneme, beş checkpoint ve bir SUCCEEDED olayı doğrulandı. Bozuk extract ve eksik prepare dosyaları ayrı testlerde yeniden üretildi. Kesilen FFmpeg adımı baştan çalışır.

## 9. Media Pipeline

Akış sırasında SHA-256 ve boyut hesaplanır. FFprobe gerçek kapsayıcı, süre ve akışları okur. Worker doğruladığı değişmez kaynağın kayıtlı metadata bilgisini kullanır. İlk ses akışından özgün örnekleme hızı ve kanal sayısında PCM24 WAV çıkarır. Bu ara dosyadan mono, 16 kHz, PCM16 WAV hazırlar. Son aşama biçim, kanal, örnekleme, örnek sayısı ve özeti doğrular. Kaynak kayıt korunur. Analiz türevi nihai miks için kullanılmamalıdır.

[Gerçek medya testleri](../tests/test_processing.py) dokuz kapsayıcıda FFmpeg ile üretilen sentetik sesi, kısa sesli MP4'ü, sessiz MP4'ü ve geçersiz içeriği kapsadı. Sessiz video incelenebilir, hazırlama görevi NO_AUDIO döner. Bir saniyelik 48 kHz WAV kurtarma testinin çıktısında tam 16.000 mono örnek ve örnek başına iki bayt ölçüldü. Tüm codec ve kapsayıcı birleşimleri denenmedi.

## 10. Backend API

[API tablosu](../README.md) proje oluşturma, liste, detay, akış yükleme, metadata, başlatma, durum, iptal, retry, artifact ve kuyruk yollarını içerir. Eski /health ve /api/system sözleşmeleri korunur. Yükleme ham ikili gövde ve URL kodlu X-Filename ile yapılır. POST isteklerinde X-DubStudio başlığı gerekir. Hatalarda code ve message döner. Örnekler 409 çakışma, 413 boyut, 415 biçim, 422 geçersiz içerik, 503 depolama ve 507 disk alanı. Artifact endpoint'i tamamlanmış işin ilgili proje kapsamındaki bilgisini verir. Medya dosyaları HTTP üzerinden yayımlanmaz.

## 11. Frontend

Projects, Project Workspace, Jobs ve System gerçek API kullanır. Tarayıcı yükleme ilerlemesini aktarılan baytlardan alır. İş ilerlemesi beş başarılı checkpoint üzerinden %20'lik dilimlerle hesaplanır. Çalışan adım içinde tahmini ilerleme üretilmez. Worker durumu süreli canlılık kaydından gelir. Vite, API'nin Host ve Origin denetimi için gelen Host değerini korur.

## 12. Security

- Yerel tek kullanıcı sınırı, loopback, Host, Origin ve istek başlığı kontrolleri uygulanır. Üretim kimlik doğrulaması yoktur. [Güvenlik notları](safety.md) geçerlidir.
- Uzantı ve kapsayıcı ailesi kontrol edilir. Kullanıcı adı veya dosya adı disk yoluna girmez. Kaynak 0400 izinle yayımlanır. Sembolik bağlantılar, olağandışı dosya tipleri ve birden fazla bağlantısı bulunan girdiler reddedilir.
- Aynı anda tek yükleme kabul edilir. Boyut, boş alan ve zaman sınırları uygulanır. Yarım yüklemeler normal hata yollarında hemen, sert kapanış sonrası aynı projenin sonraki yüklemesinde temizlenir. Süresi bitmiş işlerin geçici dosyaları geri alma sırasında temizlenir.
- Medya araçlarına komut listesi ve açık dosya tanıtıcıları verilir. Yalnız fd protokolü ve izinli demuxer listesi açıktır. En çok 32 akış, 12 saat, görüntü boyutu başına 8192 piksel, 240 FPS, 8 kanal ve 192 kHz kabul edilir. Ayrıştırma sırasında ayrıca 2 GiB adres alanı, 256 MiB tek FFmpeg tahsisi ve dosya boyutu sınırları kullanılır. FFprobe çıktısı 256 KiB ile sınırlıdır.
- Ham stderr kaydedilmez. Süre aşımında ve iptalde süreç grubu sonlandırılır. Linux ebeveyn ölümü sinyali ve no_new_privs uygulanır. Testler sentetik içerik ve geçici dizin kullanır. [Uygulanan testler](../tests/test_processing.py) dizin kaçışı, komut karakterleri, oynatma listesi, protokol kısıtı, simgesel bağlantı, bozuk veri, boyut, yetersiz alan, hatalı proje erişimi ve alt süreç denetimini içerir.

## 13. Test Results

| Kontrol | Önce | A1 | Kanıt |
|---|---:|---:|---|
| Python | 22 | 41 | unittest discover, 45,579 sn. [19 yeni test](../tests/test_processing.py) |
| Node | 3 | 3 | [status.test.mjs](../apps/web/tests/status.test.mjs), npm test |
| Canlı HTTP ve Chromium | 5 | 7 | [integration.py](../tests/integration.py), 19,191 sn |
| Toplam | 30 | 51 | Yerel son çalıştırmada 0 başarısız, 0 atlanan |

Chromium 159.0.8154.6 ile 1440 × 900 ve 390 × 844 sistem ekranları, 1280 × 800 geliştirme vekili ve masaüstü/mobil çalışma alanları kontrol edildi. İlk tarayıcı testinde Vite'ın değiştirdiği Host yüzünden proje kurulumu 403 aldı. [Vite yapılandırması](../apps/web/vite.config.mjs) düzeltildikten sonra gerçek yükleme, kuyruğa alma, worker çevrimdışı durumu, iptal, hata, yeniden deneme ve tamamlanma geçti. npm ci, tsc --noEmit, Vite üretim derlemesi, pip check, actionlint ve Bash sözdizimi denetimi başarılı.

Yerel günlükler Git dışındaki .local/a1/before ve .local/a1/after dizinlerindedir. Aynı testler [README](../README.md) komutlarıyla tekrarlanabilir. [CI](../.github/workflows/ci.yml) FFmpeg fd desteğini, Python sözdizimini, medya ve kurtarma testlerini, web testlerini ve canlı tarayıcıyı çalıştırır. Uzak sonuç, gönderim sonrasında ilgili SHA üzerinden ayrıca doğrulanır.

## 14. Resource Usage

| VDS ölçümü | Başlangıç | Birleşik test sonrası |
|---|---:|---:|
| Boş disk | 34,326 GiB | 34,314 GiB |
| Kullanılan RAM | 1.058,96 MiB | 1.074,03 MiB |
| Swap | 524 KiB | 524 KiB |
| 1 dakikalık yük ortalaması | 0,47 | 1,85 |
| Çalışan servisler | 28 | 28 |
| Dinleyen TCP/UDP satırı | 14 | 14 |

free -b, df -B1, uptime ve du -sb anlık sistem değerleridir. Sistem genelindeki yaklaşık 11,83 MiB disk farkı tüm süreçleri kapsar. Testler ve derleme birlikte /usr/bin/time ile 73,99 saniye ve 303.036 KiB en yüksek RSS verdi. Bu değer tüm süreçlerin eşzamanlı toplamı değildir. Ayrı 19 testlik medya grubunda 55.844 KiB en yüksek RSS ölçüldü. systemctl birim adları ve başlangıç zamanları ile ss dinleme listeleri birebir eşleşti. KickBot süreci görüldü. Uygulama hesabında işlevsel işlem yapılmadı.

## 15. Known Limitations

- A1 Linux üzerinde güvenilen tek kullanıcıya yöneliktir. Ağdan çok kullanıcılı erişim, içerik tarama, düşük yetkili ayrı konteyner ve tam dosya sistemi sandbox'ı uygulanmadı. Root ile internete açmayın.
- Bir projede tek kaynak ve hazırlama için ilk ses akışı vardır. Sessiz videoya ses eklenmez. 1 GiB sınırına yakın gerçek kullanıcı medyası, uzun süreli yük ve güç kesintisi denenmedi. Süre ve örnek sayısı sıkıştırılmış kaynakta codec dolgusu nedeniyle farklılık gösterebilir.
- Dosya sistemi ve SQLite tek bir atomik ortam değildir. Dosya yayımlandıktan hemen sonra DB commit'inden önce güç kaybı olursa manifesti olmayan nesne kalabilir. Böyle bir nesne başarı kabul edilmez. Yayımlanmış sahipsiz nesneler için otomatik silme politikası yoktur. Doğrulama devam eden işin kurtarılması sırasında yapılır. Tamamlanmış işlere periyodik bütünlük taraması yapılmaz.
- Worker canlılığı son lease süresince görünebilir. Arayüz periyodik sorgu kullanır. Yüksek eşzamanlılık ve farklı makineler test edilmedi. STT, konuşmacı ayrımı, çeviri, sentez, ses klonlama ve uzaktan GPU çalıştırma yoktur.

## 16. Git Changes

Başlangıç commit'i yukarıda kayıtlıdır. Değişiklikler yerel API, iş motoru, React arayüzü, CI, testler, dosya dışlamaları ve belgelerle sınırlıdır. Kaggle dosyaları, model ağırlıkları, yüklemeler, çalışma veritabanları, loglar ve ekran görüntüleri teslim commit'ine dahil edilmez. Public gönderim kullanıcı onayı gerektirir. Commit SHA ve gönderim durumu teslim mesajında bildirilir.

## 17. A2 Recommendations

Onay sonrası önce CPU için bir ASR adaptörünü, model lisansını ve disk bütçesini değerlendirin. Analiz WAV'ından zamanlı metin üretimini ayrı checkpoint'lere bölün. İzinli Türkçe, Arapça ve İngilizce örneklerle dil algılama, WER/CER, sessizlik ve kesinti ölçütleri tanımlayın. Kaggle'ı ürün bağımlılığı yapmayın. A2 başlatılmadı.

## 18. Final Acceptance Verdict

**PASS · Yerel A1 kabul kapsamı.** Gerçek dosya akışı, kalıcı durum, tek sahiplenme, adım bazında kurtarma, iptal, retry, dosya doğrulama ve tarayıcı akışları yerel testlerden geçti. Bu karar kimlik doğrulamalı internet dağıtımı veya model performansı için geçerli değildir. GitHub Actions sonucu yerel kabulden ayrı değerlendirilir.
