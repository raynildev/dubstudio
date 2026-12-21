# DubStudio A0 değerlendirme raporu

21 Aralık 2026 · İlk yerel teslim · A0 araştırma ve mimarisi kabul edildi

> **A0.1 güncellemesi** — [Güncel durum raporu](a0.1-report.md) geçerlidir. Ağ, Git çalışma dizini, sanal ortam, FFmpeg, FFprobe, Chromium, gerçek HTTP, ön yüz bağlantısı ve Apache-2.0 kararı yerelde tamamlandı. Aşağıdaki metin A0 anındaki sonuçları korur.

**Yerel kaynak ve araştırma hazır. A0'ın GitHub ve uçtan uca doğrulama kriterleri açık.** A1 başlatılmadı. Video işleme, model çıkarımı veya çalışan bir dublaj ürünü teslim edildiği iddia edilmiyor.

## Ortam ve ölçüm

| Gözlem | Sonuç |
|---|---|
| Sistem | Ubuntu 24.04.5 LTS, Linux 6.8.0-155-generic, x86_64, KVM |
| CPU | 4 mantıksal vCPU, Intel Xeon Platinum 8160 @ 2.10 GHz olarak sunuluyor. AVX2 ve AVX-512 bayrakları görünüyor. Fiziksel çekirdek tahsisi garantisi yok. |
| Bellek | 8.33 GB = 7.76 GiB toplam, son örnekte 6.71 GiB kullanılabilir. 1.92 GiB swap, o anda kullanım yok. Oturum cgroup v2 CPU ve RAM üst sınırları max. |
| Dosya sistemi | 61.29 GB = 57.08 GiB, başlangıçta 35.68 GiB ve son örnekte 35.59 GiB kullanılabilir. Kaynaklar diğer projelerle paylaşılır. |
| Hızlandırma | PCI'da Cirrus Logic GD 5446 görüntü aygıtı göründü. NVIDIA aygıtı, nvidia-smi veya kullanılabilir CUDA sürücüsü bulunmadı. CPU profili. VRAM bilinmiyor. |
| Araçlar | Python 3.12.3, pip 23.3+, Node 24.23.0, npm 11.21.3, Git 2.43.0. PATH üzerinde ffmpeg, ffprobe, gh ve Docker yok. |
| Alan ve RSS | Yerel ağaç node_modules ve derleme dahil yaklaşık 71 MiB. dist yaklaşık 236 KiB. Geçici npm kopyası ve eksik sanal ortam kaldırıldı. GNU time ile 10 Python testinde en yüksek RSS 24.25 MiB, son web derlemesinde 242.7 MiB. Bunlar süreç tepe ölçümleri, servis veya model ihtiyacı ölçülmedi. |

Sistem sorguları salt okunur çalıştı. Kaynak dizini dışında sisteme paket kurulmadı. Nginx, dinleme portları, sertifikalar, veritabanları, global Git ayarları ve diğer projeler değiştirilmedi. Model ağırlığı ve kişisel medya indirilmedi. Ortamda daha önce bulunan Playwright FFmpeg n7.0.1 özel ikilisinin yalnız sürüm satırı ayrı test edildi. Bu ikili PATH'e eklenmedi ve kodlayıcı desteği varsayılmadı.

## Teslim ve doğrulama

| Denetim | Sonuç |
|---|---|
| Python birim testleri | 10 geçti. Sağlık işleyicisi, sistem sorgusu, eksik araçlar, zaman aşımı, sahte sürücü yanıtıyla profil seçimi, görev sözleşmesi, notebook hücreleri ve Git korumaları. |
| Web | Çevrimdışı temiz npm ci, 3 Node testi, TypeScript ve Vite üretim derlemesi geçti. 49 kilit kaydında registry.npmjs.org adresi ve SHA-512 bütünlük alanı var. |
| API sözleşmesi | Gerçek health ve system işleyici sonuçları yerel JSON üzerinden TypeScript okuyucusunda denendi. HTTP taşımacılığı kullanılmadı. |
| FastAPI | 2 TestClient testi yüklenemedi. FastAPI bulunamadı. Python venv için ensurepip eksik. Sistemdeki pip ile izole kurulum denemesi de PyPI DNS erişimine takıldı. Tam Python test komutu bu ortamda başarısız. |
| Görsel ve entegrasyon | Chromium başlatma işlemi ortam tarafından engellendi. Gerçek tarayıcı, API sunucusu, mobil veya masaüstü testi yok. |
| CI | YAML yapısı ve sabit eylem kimlikleri kontrol edildi. GitHub Actions çalışmadı. |
| Kaggle | İki temiz notebook'un kod hücreleri yerel Python'da yürütüldü. Torch ve GPU yolu, Kaggle çekirdeği ve gerçek model ölçümü denenmedi. |
| Git | Betiğin sözdizimi ve yanlış hesap, farklı author/committer, hatalı hedef ve public görünürlük retleri yalıtılmış testlerle doğrulandı. Gerçek GitHub kimliği veya push denenmiş sayılmaz. |

## Araştırma sonucu ve mimari karar

[Beş proje, dokuz işlem alanı ve lisans matrisi](research.md) birincil kaynakları, sürüm örneklerini, dosya boyutlarını ve doğrulanmamış alanları içerir. İnceleme için seçilen depolar Huanshere/VideoLingo, estebanstifli/OpenDub, langswap-app/langswap, VoiceStudio-Labs/VoiceStudio ve R3gm/SoniTranslate. Öncelikli fikirler ortak terim sözlüğü, yeniden üretilebilir segmentler, model lisans göstergesi ve ana dilden ayrılan hedef dil işleridir.

CPU üzerinde önce çok dilli Whisper small INT8 ve M2M100 418M ayrı ayrı sınanmalı. Community-1 erişim koşullu, BandIt v2 ağırlıklarının paylaşım yükümlülüğü var. Chatterbox Multilingual V3 ve MuseTalk doğrudan VDS'ye yüklenmemeli. Yerel performans bilinmiyor. [Kaggle deneyi](../research/kaggle/README.md) yalnız uygun kişisel, ticari olmayan araştırmalarda ve güncel koşullar tekrar incelendikten sonra yapılabilir.

[Önerilen mimari](architecture.md) FastAPI'yi model işlemlerinden ayırır. Tek işçi, SQLite ve kalıcı iş birimleri başlangıç yükünü sınırlar. Doğrulanmış ara ürünler ve sürümlü manifestler uzun kayıtların kaldığı yerden sürdürülmesini hedefler. PostgreSQL çok işçili ortama geçiş seçeneğidir. Docker Compose isteğe bağlıdır. A0'da adaptör sözleşmesi mevcut. Depolama, kuyruk, gerçek model adaptörü, izin doğrulama ve kurtarma işçisi uygulanmadı.

## GitHub ve açık konular

Hedef bağımsız ve private raynildev/dubstudio. Bu ortamda GitHub bağlantısı doğrulanamadı. CLI yok, api.github.com DNS erişimi başarısız, proje kökündeki .git salt okunur ve geçerli Git deposu değil. Gerçek depo oluşturulmadı. Uzak hedefin varlığı veya görünürlüğü, kullanıcı oturumu ve e-posta doğrulanmadı. Proje kimliği ayarlanmadı, commit SHA, push, PR ve issue yok. [Kimlik ve teslim prosedürü](github.md) ile [kalıcı kurallar](../AGENTS.md) hazır.

Özgün kod için Apache-2.0 önerisi onaya açık. Şu an lisans verilmedi. Model ve kod hakları bağımsız. [İzin ve güvenlik ilkeleri](safety.md) uygulamadan önce kabul kriterlerine dönüştürülmeli. Başlıca riskler düşük RAM, uzun kayıtta disk büyümesi, örtüşen konuşma, lehçe ve duygu kaybı, GPU bağımlılık uyuşmazlığı, paketlerin yeniden dağıtımı ve hassas ses verileridir.

**Sonraki karar** önce A0 açık doğrulamalarını kapatmak ve proje lisansını seçmektir. [A1 planı](roadmap.md) ancak ayrıca onaylanırsa güvenli yerel alım, medya inceleme, PCM türevi ve kesintiden toparlanmayı kapsar. Public yayın ayrı açık onay gerektirir.
