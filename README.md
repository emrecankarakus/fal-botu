# Falhane

Telegram üzerinden günlük burç, bir veya üç kartlı tarot ve beş fotoğraflı kahve falı sunan Python 3.12 uygulaması.

## Kullanım

- /start ve /help menüyü gösterir.
- /gununfali aslan erkek günlük yorum üretir.
- /kahvefali beş farklı fotoğraf toplar. /tarot ile başka bir açılıma geçilebilir.
- /iptal devam eden işlemi temizler.

Sohbet durumu, sohbet ve kullanıcı kimlikleriyle ayrılır. 10 dakika hareketsizlikte oturum geçersiz olur. Süre aşımı sonraki mesajda kontrol edilir. Sınır, sohbet ve kullanıcı başına dakikada altı yorum denemesidir.

## Sürümler

- `prod` Telegram'da çalışan sürümün kaynak kodunu tutar. Dağıtım ayrı bir işlemdir.
- `dev` geliştirme, çevrimdışı testler ve görüntü işleme deneyleri içindir.
- `main` önceki sürümü korur.

Değişiklikleri `dev` dalında deneyin. İncelenen uygulama değişikliklerini `prod` dalına alın ve yalnızca doğrulanmış sürümü dağıtın. GitHub'a kod göndermek çalışan botu güncellemez.

## Dev testleri

[Hibrit görüntü deneyi ve karşılaştırma sonuçları](experiments/RESULTS.md) fincan ve tabak ayrımını, süreleri ve token kullanımını içerir.

Python 3.12 ile proje dizininde çalıştırın.

```sh
python -m pip install -r requirements.txt numpy==2.2.6 opencv-python-headless==4.12.0.88
python -B tests/run_offline.py
uv run --script experiments/vision_lab.py
```

Test çalıştırıcısı sahte anahtarlar ve geçici bir çalışma dizini kullanır. Python ağ bağlantısı girişimlerini engeller ve böyle bir girişim olursa testi başarısız sayar. Görüntü deneyi varsayılan olarak beş sentetik örnek kullanır. Çıktılar yerel `.build/vision/` dizinine yazılır.

Etkileşimli deneme için yalnızca ayrı bir test botunun anahtarlarını `.env.dev` dosyasına `DEV_TELEGRAM_TOKEN` ve `DEV_OPENAI_API_KEY` olarak yazın. Bu isteğe bağlıdır ve gerçek API kullanımı ücret oluşturabilir. Çevrimdışı testlerde bu dosya gerekmez. Canlı webhook'a test güncellemesi göndermeyin.

## Uygulama

Telegram güncellemeleri gizli bir başlıkla doğrulanır ve FIFO kuyruğunda sırayla işlenir. AWS Lambda çalışanı oturumları DynamoDB'de, kabul edilen fotoğrafları özel S3 alanında saklar. Model çağrıları OpenAI Responses API üzerinden yapılır.

`deploy/package.py` izin listesindeki uygulama dosyalarını ve Python bağımlılıklarını paketler. Canlı ortam ayarları, webhook yönetimi, kimlik bilgileri ve kullanıcı verileri depoda tutulmaz. Testler için `dev` dalına geçin.
