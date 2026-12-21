# Telefondan Kaggle ortam kontrolü

Bu rehber bir notebook içe aktarımı içindir. Ücretli hizmet, API, müşteri işi, üretim işçisi, tünel veya sürekli çalışan sunucu kurulmaz. Önce [güncel koşulları](https://www.kaggle.com/terms) ve [Notebook rehberini](https://www.kaggle.com/docs/notebooks) kontrol edin. Yalnız izin verilen kişisel, dahili ve ticari olmayan araştırmalarda kullanın. Kişisel ses, yüz, özel proje, parola veya token yüklemeyin. Uygunluk belirsizse Kaggle oturumu başlatmayın.

## 1. Dosyayı hazırlayın

- [00_environment.ipynb](00_environment.ipynb) dosyasını telefona indirin. ZIP aldıysanız önce Dosyalar uygulamasında açıp research/kaggle klasörüne gidin. Tüm proje arşivini yüklemeyin.
- Android'de İndirilenler, iPhone'da Dosyalar → İndirilenler bölümüne bakın. Uzantının .ipynb kaldığından emin olun. Kaynak kod metin olarak açılırsa bağlantıyı basılı tutup indirme seçeneğini kullanın.
- [01_benchmark.ipynb](01_benchmark.ipynb) ayrı bir ölçüm şablonudur. İlk kontrol için gerekmez.

## 2. İçeri aktarın

1. Chrome veya Safari ile [Kaggle Code](https://www.kaggle.com/code) sayfasını açıp kendi hesabınızla oturum açın. Hesap doğrulaması istenirse resmi Kaggle ekranından tamamlayın.
2. Telefonu yatay çevirin. Menüler görünmüyorsa Chrome'da üç nokta → Masaüstü sitesi, Safari'de sayfa menüsü → Masaüstü Web Sitesi İste seçeneğini deneyin.
3. **New Notebook** ile özel bir Python notebook'u açın. Düzenleyicide **File → Import Notebook** veya içe aktarma/yükleme seçeneğini arayın. Menü adları sürüme göre değişebilir. Yerel dosyalardan 00_environment.ipynb seçin. Bu işlem veri kümesi yüklemekten farklıdır.
4. Gizlilik ayarının **Private**, İnternet seçeneğinin kapalı olduğundan emin olun. Dosyayı gözden geçirin. Hücreler paket veya model indirmez.
5. Önce CPU ile **Run All** çalıştırın. GPU deneyi için hakkınız varsa **Settings → Accelerator → GPU** seçin. Oturum yeniden başlatılabilir. Yeniden **Run All** çalıştırın. GPU seçilemiyorsa hesap uygunluğu ve kalan kotayı kontrol edin. Kaynak ayırma garantisi yoktur.

## 3. Sonucu okuyun

- cpu_model işlemci adı, affinity_cpus sürecin erişebildiği mantıksal CPU sayısıdır. host_ram_bytes ve host_available_bytes ana makine görünümüdür. cgroup_v2 alanı görünen kısıtları ayrıca verir. null bilinmeyen veya görünür sınır bulunmayan alanı ifade eder.
- disk_total_bytes ve disk_free_bytes çalışma dosya sistemine aittir. Bayt değerini GiB için 1.073.741.824'e bölün. Bu alanlar hesabınızın kayıt kotasını göstermez.
- torch kurulu PyTorch sürümüdür. torch_cuda_build derleme sürümüdür. cuda_available kullanılabilirliği gösterir. gpu listesinde her kartın modelini, VRAM miktarını ve smoke değerini kontrol edin.
- smoke değeri passed ise yalnız küçük bir tensör toplaması çalışmıştır. Boş liste, null veya failed sonucu GPU başarısı sayılmaz. Gerçek model performansı ölçülmez.
- ffmpeg veya ffprobe null ise o komut PATH üzerinde bulunamamış veya yanıt vermemiştir.

İş bittiğinde oturumu durdurun. Paylaşım öncesinde çıktıları temizleyin ve notebook'u özel tutun. Benchmark için yalnız uygun lisanslı, kişisel olmayan örnekler ile ayrı [ölçüm yönergesini](README.md) kullanın. Bu telefon adımları fiziksel cihazda doğrulanmadı.
