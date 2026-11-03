# Windows deneme paketi v5.4

**Bu ZIP bir Windows EXE degil, EXE olusturabilen kaynak ve derleme paketidir.** Bu ortamda .NET SDK bulunmadigindan EXE derlemesi dogrulanamadi.

1. Windows 10/11 x64 bilgisayarda **.NET 8 SDK** kurun (runtime tek basina yeterli degildir).
2. ZIP dosyasini acin. `WINDOWS-OLUSTUR.bat` dosyasini calistirin.
3. Basarili olursa `Windows-Uygulamasi/AIOlayYeri.exe` acin.
4. Yalnizca duvar cizme/kaydetme gibi editor islemleri icin Python gerekli degildir.
5. Video analizi icin ayrica Python 3 kurun ve `pip install -r requirements.txt` komutunu calistirin. Windows'ta `python` komutu erisilebilir olmalidir.
6. Test: `python -m unittest discover -s Tests -q`.

## Ilk deneme
- Programi acin; **Duvar Ciz** ile iki noktaya tiklayin.
- **Sec / Tasi** ile duvari secip yeni konuma tiklayin.
- **Geri Al** ve **Projeyi Kaydet** deneyin.
- Sonra kisa bir MP4 video secip **Videoyu Analiz Et** deneyin.

## Sinirlar
- Video cizgi tespiti, otomatik kat plani veya gercek olcu degildir.
- Windows derlemesi ve gercek video testi bu ortamda yapilamadi.
- Mekansal hafiza varsayilan olarak kapalidir, istege baglidir.
- Kisisel/hassas videolarinizi yalnizca guvendiginiz cihazlarda isleyin.
