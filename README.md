# AI Olay Yeri Kroki v3.9 — toplu geliştirme (v3.7–v3.9)

Bu pakette üç geliştirme adımı tek seferde birleştirildi:

- **v3.7:** İnsan tarafından şematik konumlandırılan duvar/kapı açıklığı/işaret önerileri için katı JSON doğrulaması; kaynak kare referansı ve video SHA-256 zorunlu.
- **v3.8:** Aday başına `pending / approved / rejected` inceleme kararları; yalnızca açıkça onaylananların dışa aktarılması, aynı aday kimliğinin iki kez eklenmemesi (Python modülü).
- **v3.9:** WPF editöründe **Onaylı Kroki Adaylarını İçe Aktar** düğmesi; kaynak video SHA-256 kontrolü, geçersiz koordinat reddi, açık kullanıcı onayı, geri alma.

**Önemli sınırlama:** Bu otomatik video-duvar tespiti değildir. Görüntü koordinatları fiziksel kroki koordinatına çevrilmez; önerilerin şematik yerleşimi insan tarafından verilmelidir. WPF `SketchItem` modelinde `CandidateId` korunur ve aynı kimlikli adayın tekrar içe aktarılması engellenir. Windows derlemesi bu ortamda doğrulanmamıştır.

## Komutlar

```bash
python AI-Engine/sketch_proposals.py Examples/schematic_proposals.json --template review_decisions.json
# review_decisions.json içinde yalnızca doğruladığınız adayları approved yapın
python AI-Engine/sketch_proposals.py Examples/schematic_proposals.json --decisions review_decisions.json --output approved_candidates.json
python -m unittest discover -s Tests -q
```

Kaynak video SHA-256 değeri örnekte yalnızca sentetik test değeridir; gerçek videonun SHA-256'sı ile değiştirilmeli. Mekânsal hafıza isteğe bağlıdır. Mevcut önceki sürüm dosyaları korunmuştur.

## v4.0 — otomatik görüntü çizgisi adayları (gerçek OpenCV işlemi)

Bu aşama video karelerinde **Canny + HoughLinesP** kullanarak düz kenar/çizgi adayları üretir.
Çıktı `normalized_image_xy` koordinatlarındadır: **bunlar duvar, kapı, oda veya kuş bakışı kroki değildir**.
Çizgilerin hangi fiziksel nesneye ait olduğu bilinmez. Kapı tespiti veya zamanlar arası güvenilir
nesne eşleştirmesi bu sürümde yoktur. Her aday `pending` başlar; otomatik onay yoktur.

Önce `engine.py` ile video kareleri çıkarılır, ardından:

```bash
python AI-Engine/engine.py --video video.mp4 --output analiz --interval 2 --max-frames 60
python AI-Engine/image_candidates.py analiz/analysis.json --output analiz/image_candidates.json
```

`image_candidates.html` tarayıcıda internet olmadan açılır; şematik çizim değil, kare başına
bulunan çizgilerin **görüntü koordinatındaki** basit önizlemesidir. Kaynak video yerel kalır.
Test: `python -m unittest discover -s Tests -q`. Windows WPF derlemesi henüz doğrulanmadı.

## v4.1–v4.3: Zamansal görüntü kanıtı (deneysel)

- `AI-Engine/temporal_evidence.py` kareler arası **görüntü koordinatındaki** benzer çizgileri geçici takip gruplarına ayırır.
- Geçici gruplar fiziksel duvar, oda veya kapı kimliği değildir. Perspektif, kamera hareketi ve paralaks nedeniyle yanlış eşleşmeler olabilir.
- Çıktıdaki her grup `pending` durumundadır; otomatik krokiye ekleme ve otomatik onaylama yoktur.
- Kapı tanıma, gerçek ölçekli kroki üretimi ve Windows ile entegrasyon bu sürümde tamamlanmamıştır.

```bash
python AI-Engine/temporal_evidence.py image_candidates.json --output temporal_tracklets.json
python -m unittest discover -s Tests -q
```

## v4.6 – Kamera hareketi kanıtı (deneysel)
- `AI-Engine/camera_motion.py`: ORB özellik eşleştirme, Lowe oran testi ve RANSAC homografi.
- Kare çiftleri için eşleşme, iç nokta sayısı, oran ve **yalnızca incelemelik** homografi JSON raporu.
- Örnek: `python AI-Engine/camera_motion.py analysis.json --output motion_review.json`
- Ölçek, gerçek kamera konumu, oda/kapı kimliği ve 2B kat planı **çıkarılmaz**.
- Gerçek telefon videosu ve Windows masaüstü uygulaması uçtan uca doğrulanmadı.


## v4.7–v4.9: İsteğe bağlı, insan onaylı görüntü örtüşme grafiği

`AI-Engine/reviewed_place_graph.py` yalnızca kullanıcı tarafından incelenen kare eşleşmelerini graf olarak kaydeder. **Varsayılan kapalıdır**; `--enable` olmadan görüntü veya analiz dosyası bile açılmaz. `same_place` kararı, fiziksel oda veya kapı kimliği değildir. Otomatik birleştirme, zincirleme eşleştirme ve metrik konum çıkarımı yapılmaz. Kaynak video SHA-256 kontrolü ve tekrar/yanlış kare doğrulaması vardır.

```bash
python AI-Engine/reviewed_place_graph.py analiz/analysis.json analiz/revisit_reviewed.json --output analiz/place_graph.json --enable
python -m unittest discover -s Tests -q
```

Bu sürüm Windows derlemesi veya gerçek telefon videosuyla uçtan uca doğrulanmamıştır.


## v5.0 — Birleşik yerel inceleme akışı

Önce video kareleri çıkarılır, ardından tek komutla çizgi adayları, geçici çizgi takipleri ve isteğe bağlı ORB/RANSAC hareket incelemesi oluşturulur:

```bash
python AI-Engine/engine.py --video video.mp4 --output analiz --interval 2 --max-frames 60
python AI-Engine/review_pipeline.py analiz/analysis.json --motion
```

`analiz/index.html` çevrimdışı inceleme girişidir. `--motion` isteğe bağlıdır; yavaş bilgisayarlarda çıkarılabilir. Bu komut **kroki oluşturmaz**, duvar/kapı tespit etmez, görüntü koordinatlarını plan koordinatlarına dönüştürmez ve mekânsal hafızayı açmaz. Her çizgi adayı inceleme gerektirir. Windows uygulamasıyla uçtan uca bağlantı ve gerçek videolarla doğrulama henüz yapılmadı.


## v5.1–v5.3 — Kare işaretlerini insan onayına bağlama

- `AI-Engine/annotation_review.py`: `review.html` içinden dışa aktarılan `frame_annotations.json` dosyasını kaynak video SHA-256, kare, zaman, tür, görüntü koordinatları ve boyut sınırları açısından doğrular.
- Yerel `annotation_review.html` sayfasında her işaret için onay / ret / beklet kararı alınabilir.
- Kararlar `annotation_decisions.json` olarak kaydedilir; aynı kimliğin birden fazla kez karara bağlanması engellenir.
- Onaylanan **görüntü işaretleri** fiziksel duvar/kapı onayı sayılmaz ve otomatik krokiye eklenmez.

```bash
python AI-Engine/annotation_review.py analiz/analysis.json analiz/frame_annotations.json --output analiz
# annotation_review.html üzerinden kararları kaydedin
python AI-Engine/annotation_review.py analiz/analysis.json analiz/frame_annotations.json --output analiz --decisions analiz/annotation_decisions.json
python -m unittest discover -s Tests -q
```

Windows derlemesi ve gerçek telefon videosuyla uçtan uca test henüz doğrulanmadı.
