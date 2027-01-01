# Dev kahve falı deneyi

**Karar** — Dev’de renkli karelerle yüzeyi ayırt eden promptu kullanıyoruz. Gri yardımcı görüntü yalnız karşılaştırma aracında açık. Canlı model ve Telegram akışı değişmedi.

## Aynı görüntü, üç farklı girdi

Yedi ayrı fotoğrafın her birini tek tek gpt-4.1-mini ile üç kez, her yöntem için bir kez yorumlattık. Çağrı sırası kareden kareye döndü. Her yöntemde aynı boyutlandırılmış, yeniden kodlanmış renkli JPEG, düşük detay ayarı ve aynı çıktı sınırı kullanıldı. Tek fotoğrafla çalışıldığını belirten ortak bir cümle ekledik. Bu yüzden sonuçlar botun beş fotoğraflı akışını doğrudan ölçmüyor.

| Yöntem | Ortalama giriş tokenı | Medyan API süresi | 120–180 kelime |
| --- | ---: | ---: | ---: |
| Canlıdaki prompt ve renkli fotoğraf | 1.446 | 4,34 sn | 5/7 |
| İlk dev promptu ve renkli fotoğraf | 1.464 | 4,30 sn | 6/7 |
| İlk dev promptu, renkli fotoğraf ve gri detay | 2.064 | 4,99 sn | 7/7 |

Tokenlar API kullanım alanından, süreler istemciden alındı. Bu süreler hazırlık ve Telegram teslimini içermiyor. Ek görüntü ve onu tanıtan cümle ilk dev promptuna göre yaklaşık 600 giriş tokenı ekledi. Kelime sınırına uyum, yorumun doğru bir gözleme dayandığını göstermez.

Bir karede hibrit yorum koyu kemerin altındaki aydınlık şeritleri daha iyi betimledi. Başka birinde yorumdaki orman ve rüzgâr benzetmeleri görünür izleri gölgede bıraktı. Birlikte görünen fincan ve tabakta üç yöntem de halkayı yanlış yüzeye yerleştirdi. Bu küçük örneklem genel bir kalite üstünlüğü göstermiyor.

## Fincan ve tabak ayrımı

İkinci turda ilk hatalı kareye dört farklı tabak fotoğrafı ekledik. Her birini canlı prompt ve yüzey ayrımı talimatı eklenmiş dev promptuyla renkli olarak karşılaştırdık. İlk cümlede halkanın yalnızca doğru yüzeye yerleştirilmesini aradık. Canlı prompt dört karede fincan, birinde fincan ve tabak birlikte dedi. Dev promptu beşinde de tabak dedi. Aynı fotoğraflardan biri ilk hatayı geliştirmede kullandığımız örnekti. Diğer dört tabak ilk turda yoktu.

Son olarak yeni promptla beş fincan fotoğrafında yüzeyi kontrol ettik. Beşinde de fincanı tanıdı. Birinde soldaki belirgin izi sağa yerleştirdi. Bunlar elle değerlendirilmiş, tek çalıştırmalık gözlemler. Gelecek tahminlerinin doğruluğu ölçülmedi.

## Tekrarlama

Python 3.12 ile proje kökünde çalıştırın.

```sh
python -m pip install -r requirements.txt numpy==2.2.6 opencv-python-headless==4.12.0.88
python -B tests/run_offline.py
python -m experiments.compare_coffee local-data/fincan.jpg
```

Son komut yalnız yerel önizleme yapar. Net bir aday bulunduğunda beş kareden en fazla birinin kontrastı artırılmış gri kırpımı eklenir. İki seviyeli siyah-beyaz maske modele gönderilmez. Fincan adayı bulunması fotoğrafın uygun olduğunu kanıtlamaz. Beş kareyle model karşılaştırmasında önce yalnız renkli kareler doğrulanır. Tek kare modu doğrulamayı atlar ve sadece inceleme içindir.

İzinli verilerle gerçek API deneyi için `DEV_OPENAI_API_KEY` ortam değişkenini veya `.env.dev` dosyasını kullanın. `--send` seçilen fotoğrafları OpenAI'a gönderir ve ücret oluşturur. `--show-text` yalnız elle inceleme içindir. İlk turu `--send --first-prompt`, ikinci turu `--send --no-detail` ile tekrarlayabilirsiniz. Herhangi bir gerçek API çağrısı CI dışında yapılır. Veriyi, anahtarları ve model çıktısını depoya eklemeyin.

## Kullanılan herkese açık fotoğraflar

- İlk turda [Kahve falı 1](https://commons.wikimedia.org/wiki/File:Kahve_fal%C4%B1_1.jpg), [Kahve falı 2](https://commons.wikimedia.org/wiki/File:Kahve_fal%C4%B1_2.jpg), [Coffereading](https://commons.wikimedia.org/wiki/File:Coffereading.jpg), [Restos de café para adivinar](https://commons.wikimedia.org/wiki/File:Restos_de_caf%C3%A9_para_adivinar.jpg), [Fal Santrali](https://www.falsantrali.com/blog/kahve-fali-nasil-bakilir-baslangic-rehberi/), [Golden Fortune](https://altinfalci.com/products/traditional-ottoman-coffee-cup-reading) ve [Travesías](https://www.travesiasdigital.com/comida/cafe-turco/) kullanıldı.
- İkinci turda Kahve falı 2 ile [tabak 1](https://www.kizlarsoruyor.com/astroloji-burclar/q26046860-ne-cikmis-falda), [tabak 2](https://www.zaytung.com/blgdetay.asp?newsid=277859), [tabak 3](https://www.kizlarsoruyor.com/astroloji-burclar/q25256070-arkadaslar-lutfen-biri-falima-bakabilir-mii) ve [tabak 4](https://www.kizlarsoruyor.com/astroloji-burclar/q26316930-kahve-fali-bakmayi-bilen-var-mi) kullanıldı. Fincan kontrolü ilk turdaki son beş kareyle yapıldı.
