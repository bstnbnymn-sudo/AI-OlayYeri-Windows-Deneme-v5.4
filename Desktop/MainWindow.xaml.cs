using System.Security.Cryptography;
using System.Diagnostics;
using System.Text;
using System.IO;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Threading;
using Microsoft.Win32;

namespace AIOlayYeri;
public partial class MainWindow : Window
{
    private readonly List<SketchItem> items = new();

    private readonly List<FrameMark> frameMarks = new();
    private CancellationTokenSource? analysisCancellation;
    private Point? start;
    private List<SketchItem>? openingUndoSnapshot;
    private string mode = "wall";
    private int selectedIndex = -1;
    private Point? moveOrigin;
    private int selectedEndpoint = -1;
    private double ZoomFactor => ZoomSlider?.Value ?? 1.0;
    private readonly Stack<List<SketchItem>> editHistory = new();
    private const int MaxUndoSteps = 50;
    private void RememberEdit()
    {
        if (editHistory.Count >= MaxUndoSteps)
        {
            var recent = editHistory.Reverse().Skip(1).ToArray();
            editHistory.Clear();
            foreach (var entry in recent) editHistory.Push(entry);
        }
        editHistory.Push(items.ToList());
    }
    private double Snap(double coordinate) => SnapToGrid.IsChecked == true
        ? Math.Clamp(Math.Round(coordinate * 40) / 40, 0, 1) : coordinate;

    private string? videoPath;
    private string? lastAnalysisPath;
    private const double PageWidth = 1000, PageHeight = 700;
    public MainWindow()
    {
        InitializeComponent();
        var ram = GC.GetGCMemoryInfo().TotalAvailableMemoryBytes / (1024.0 * 1024 * 1024);
        var cpu = Environment.ProcessorCount;
        var profile = ram < 7 ? "Eco" : ram < 15 ? "Balanced" : "Performance (CPU)";
        HardwareText.Text = $"İşlemci iş parçacığı: {cpu}\nKullanılabilir bellek üst sınırı (yaklaşık): {ram:0.0} GB\nÖnerilen başlangıç profili: {profile}\n\nGPU tespiti sonraki sürümde eklenecek.";
        SpatialMemoryEnabled.Checked += (_, _) => Redraw();
        SpatialMemoryEnabled.Unchecked += (_, _) => Redraw();
        Redraw();
    }
    private async void ChooseVideo_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "Video|*.mp4;*.mov;*.avi;*.mkv|Tüm dosyalar|*.*" };
        if (dialog.ShowDialog() != true) return;
        try
        {
            var newPath = dialog.FileName;
            if (videoPath != null && !string.Equals(Path.GetFullPath(videoPath), Path.GetFullPath(newPath), StringComparison.OrdinalIgnoreCase))
            {
                bool different;
                if (File.Exists(videoPath))
                {
                    var oldHash = Convert.ToHexString(await Task.Run(() => HashVideo(videoPath)));
                    var newHash = Convert.ToHexString(await Task.Run(() => HashVideo(newPath)));
                    different = oldHash != newHash;
                }
                else different = true;
                if (different && (items.Count != 0 || frameMarks.Count != 0 || graphViewPath != null))
                {
                    if (MessageBox.Show("Yeni video farklı. Önceki kroki, kapı eşleştirmeleri ve inceleme kayıtları yeni videoya ait sayılamaz. Yeni ve boş bir projeyle devam edilsin mi?", "Video kimliği değişti", MessageBoxButton.YesNo, MessageBoxImage.Warning) != MessageBoxResult.Yes)
                        return;
                    items.Clear(); editHistory.Clear(); frameMarks.Clear(); RefreshMarks();
                    graphViewPath = null; latestMergedGraph = null; latestUndoSnapshot = null;
                    currentDoorReviewPath = null; currentRevisitReviewPath = null;
                    sketchBeforeLastMerge = null; sketchAfterLastMerge = null;
                    DoorChoice.ItemsSource = null; lastAnalysisPath = null;
                    GraphCanvas.Visibility = Visibility.Collapsed; SketchCanvas.Visibility = Visibility.Visible;
                    Redraw();
                }
            }
            videoPath = newPath; VideoText.Text = Path.GetFileName(videoPath);
            VideoPlayer.Source = new Uri(Path.GetFullPath(videoPath)); VideoPlayer.Stop();
            StatusText.Text = "Video yüklendi. Kapı krokisi yalnızca doğrulanan kaynak videoyla ilişkilendirilir.";
        }
        catch (Exception ex) { MessageBox.Show("Video seçilemedi: " + ex.Message); }
    }
    private async void Analyze_Click(object sender, RoutedEventArgs e)
    {
        if (videoPath == null || !File.Exists(videoPath)) { MessageBox.Show("Önce bir video seçin."); return; }
        if (analysisCancellation != null) return;
        var engine = FindEngine();
        if (engine == null) { MessageBox.Show("AI-Engine/engine.py bulunamadı. Proje klasör yapısını koruyun."); return; }
        var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
            "AIOlayYeri", "Analyses", DateTime.UtcNow.ToString("yyyyMMdd_HHmmss_fff"));
        Directory.CreateDirectory(folder);
        double[]? intrinsics;
        try { intrinsics = ReadIntrinsics(); }
        catch (Exception ex) { MessageBox.Show(ex.Message, "Kalibrasyon hatası"); return; }
        analysisCancellation = new CancellationTokenSource();
        AnalyzeButton.IsEnabled = false;
        AnalysisText.Text = "Analiz sürüyor...";
        StatusText.Text = "Yerel video analizi başlatıldı.";
        try
        {
            var start = new ProcessStartInfo("python") { UseShellExecute = false, RedirectStandardOutput = true,
                RedirectStandardError = true, CreateNoWindow = true };
            start.ArgumentList.Add(engine);
            start.ArgumentList.Add("--video"); start.ArgumentList.Add(videoPath);
            start.ArgumentList.Add("--output"); start.ArgumentList.Add(folder);
            start.ArgumentList.Add("--motion");
            if (intrinsics != null)
            {
                var names = new[] { "--fx", "--fy", "--cx", "--cy" };
                for (int i = 0; i < 4; i++)
                {
                    start.ArgumentList.Add(names[i]);
                    start.ArgumentList.Add(intrinsics[i].ToString(System.Globalization.CultureInfo.InvariantCulture));
                }
            }
            using var process = new Process { StartInfo = start };
            process.Start();
            using var cancelRegistration = analysisCancellation.Token.Register(() => { try { if (!process.HasExited) process.Kill(true); } catch { } });
            var stdoutTask = process.StandardOutput.ReadToEndAsync();
            var stderrTask = process.StandardError.ReadToEndAsync();
            await process.WaitForExitAsync();
            var stdout = await stdoutTask;
            var stderr = await stderrTask;
            analysisCancellation.Token.ThrowIfCancellationRequested();
            if (process.ExitCode != 0) throw new InvalidOperationException(string.IsNullOrWhiteSpace(stderr) ? stdout : stderr);
            using var document = JsonDocument.Parse(stdout);
            var root = document.RootElement;
            var frames = root.GetProperty("frames").GetArrayLength();
            var motion = root.GetProperty("motion");
            var pairs = motion.GetProperty("pairs_analyzed").GetInt32();
            var tracked = motion.GetProperty("pairs_with_tracks").GetInt32();
            lastAnalysisPath = Path.Combine(folder, "analysis.json");
            var poses = motion.GetProperty("relative_poses_estimated").GetInt32();
            var quality = root.GetProperty("quality");
            var weak = quality.GetProperty("pairs_with_weak_tracking").GetInt32();
            var blurry = quality.GetProperty("frames_with_low_sharpness").GetInt32();
            AnalysisText.Text = $"Kare: {frames}\nHareket çiftleri: {pairs}\nİzleme bulunan: {tracked}\nZayıf izleme çiftleri: {weak}\nDüşük netlikli kareler: {blurry}\nGöreli poz tahmini: {poses}\nSonuç: {folder}";
            StatusText.Text = "Analiz tamamlandı. Otomatik kroki üretilmedi.";
        }
        catch (OperationCanceledException) { AnalysisText.Text = "Analiz iptal edildi."; StatusText.Text = "İptal edildi."; }
        catch (Exception ex) { AnalysisText.Text = "Analiz başarısız."; MessageBox.Show("Analiz hatası: " + ex.Message + "\nPython ve opencv-python kurulumunu kontrol edin."); }
        finally { analysisCancellation.Dispose(); analysisCancellation = null; AnalyzeButton.IsEnabled = true; }
    }
    private double[]? ReadIntrinsics()
    {
        var inputs = new[] { FxInput.Text.Trim(), FyInput.Text.Trim(), CxInput.Text.Trim(), CyInput.Text.Trim() };
        if (inputs.All(string.IsNullOrEmpty)) return null;
        if (inputs.Any(string.IsNullOrEmpty)) throw new ArgumentException("Dört kamera değeri de girilmeli veya tümü boş bırakılmalı.");
        var values = new double[4];
        for (int i = 0; i < 4; i++)
            if (!double.TryParse(inputs[i], System.Globalization.NumberStyles.Float,
                System.Globalization.CultureInfo.InvariantCulture, out values[i]) || !double.IsFinite(values[i]))
                throw new ArgumentException("Kamera değerleri noktalı ondalık sayı olmalı (ör. 850.5).");
        if (values[0] <= 0 || values[1] <= 0 || values[2] < 0 || values[3] < 0)
            throw new ArgumentException("Odak uzaklıkları pozitif, merkez koordinatları sıfır veya pozitif olmalı.");
        return values;
    }
    private void OpenAnalysis_Click(object sender, RoutedEventArgs e)
    {
        if (lastAnalysisPath == null || !File.Exists(lastAnalysisPath))
        { MessageBox.Show("Bu oturumda tamamlanmış analiz raporu yok."); return; }
        Process.Start(new ProcessStartInfo(lastAnalysisPath) { UseShellExecute = true });
    }
    private void OpenReview_Click(object sender, RoutedEventArgs e)
    {
        if (lastAnalysisPath == null) { MessageBox.Show("Önce video analizi yapın."); return; }
        var report = Path.Combine(Path.GetDirectoryName(lastAnalysisPath)!, "review.html");
        if (!File.Exists(report)) { MessageBox.Show("Görsel inceleme raporu bulunamadı."); return; }
        Process.Start(new ProcessStartInfo(report) { UseShellExecute = true });
    }
    private async void Matching_Click(object sender, RoutedEventArgs e)
    {
        if (lastAnalysisPath == null || !File.Exists(lastAnalysisPath))
        { MessageBox.Show("Önce video analizini tamamlayın."); return; }
        var folder = Path.GetDirectoryName(lastAnalysisPath)!;
        var engine = FindEngine();
        if (engine == null) { MessageBox.Show("Python motoru bulunamadı."); return; }
        var scriptDir = Path.GetDirectoryName(engine)!;
        MatchingButton.IsEnabled = false;
        StatusText.Text = "Kare eşleşmeleri hesaplanıyor...";
        try
        {
            foreach (var script in new[] { "frame_matching.py", "matching_review.py" })
            {
                var info = new ProcessStartInfo("python")
                { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true };
                info.ArgumentList.Add(Path.Combine(scriptDir, script));
                info.ArgumentList.Add(folder);
                using var process = Process.Start(info) ?? throw new InvalidOperationException("Python başlatılamadı.");
                var output = process.StandardOutput.ReadToEndAsync();
                var errors = process.StandardError.ReadToEndAsync();
                await process.WaitForExitAsync();
                var stderr = await errors;
                await output;
                if (process.ExitCode != 0) throw new InvalidOperationException(stderr);
            }
            var report = Path.Combine(folder, "matches_review.html");
            if (!File.Exists(report)) throw new FileNotFoundException("Rapor üretilemedi.");
            Process.Start(new ProcessStartInfo(report) { UseShellExecute = true });
            StatusText.Text = "Kare eşleşme raporu açıldı. Bu bir kroki değildir.";
        }
        catch (Exception ex) { MessageBox.Show("Eşleşme analizi başarısız: " + ex.Message); }
        finally { MatchingButton.IsEnabled = true; }
    }
    // v2.2: Review is deliberately separate from the sketch and identity-merging pipeline.
    private async void Revisit_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true)
        { StatusText.Text = "Mekânsal hafıza kapalı; geri dönüş analizi çalıştırılmadı."; return; }
        if (lastAnalysisPath == null || !File.Exists(lastAnalysisPath))
        { MessageBox.Show("Önce video analizini tamamlayın."); return; }
        var engine = FindEngine();
        if (engine == null) { MessageBox.Show("Python motoru bulunamadı."); return; }
        var scriptDir = Path.GetDirectoryName(engine)!;
        var folder = Path.GetDirectoryName(lastAnalysisPath)!;
        RevisitButton.IsEnabled = false;
        StatusText.Text = "Geri dönüş adayları hesaplanıyor...";
        try
        {
            foreach (var script in new[] { "revisit_candidates.py", "revisit_review.py" })
            {
                var scriptPath = Path.Combine(scriptDir, script);
                if (!File.Exists(scriptPath)) throw new FileNotFoundException("Eksik modül", scriptPath);
                var info = new ProcessStartInfo("python")
                { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true };
                info.ArgumentList.Add(scriptPath);
                info.ArgumentList.Add(folder);
                using var process = Process.Start(info) ?? throw new InvalidOperationException("Python başlatılamadı.");
                var stdout = process.StandardOutput.ReadToEndAsync();
                var stderr = process.StandardError.ReadToEndAsync();
                await process.WaitForExitAsync();
                var errors = await stderr;
                await stdout;
                if (process.ExitCode != 0) throw new InvalidOperationException(errors);
            }
            var report = Path.Combine(folder, "revisit_review.html");
            if (!File.Exists(report)) throw new FileNotFoundException("İnceleme raporu üretilemedi.");
            Process.Start(new ProcessStartInfo(report) { UseShellExecute = true });
            StatusText.Text = "İnceleme açıldı. Kararlar kapı veya oda kimliklerini otomatik birleştirmez.";
        }
        catch (Exception ex) { MessageBox.Show("Geri dönüş incelemesi başarısız: " + ex.Message); }
        finally { RevisitButton.IsEnabled = true; }
    }
    // v2.3: Explicit review import; never changes room/door identities or sketch geometry.
    private async void ImportRevisit_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true)
        { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        if (lastAnalysisPath == null || !File.Exists(lastAnalysisPath))
        { MessageBox.Show("Önce video analizi ve geri dönüş incelemesini tamamlayın."); return; }
        var folder = Path.GetDirectoryName(lastAnalysisPath)!;
        if (!File.Exists(Path.Combine(folder, "revisit_candidates.json")))
        { MessageBox.Show("Önce geri dönüş adaylarını oluşturun."); return; }
        var dialog = new OpenFileDialog { Filter = "İnceleme kararları|*.json", Title = "revisit_decisions.json dosyasını seçin" };
        if (dialog.ShowDialog() != true) return;
        var engine = FindEngine();
        if (engine == null) { MessageBox.Show("Python motoru bulunamadı."); return; }
        var script = Path.Combine(Path.GetDirectoryName(engine)!, "revisit_review.py");
        ImportRevisitButton.IsEnabled = false;
        try
        {
            var info = new ProcessStartInfo("python")
            { UseShellExecute = false, RedirectStandardOutput = true, RedirectStandardError = true, CreateNoWindow = true };
            info.ArgumentList.Add(script);
            info.ArgumentList.Add(folder);
            info.ArgumentList.Add("--decisions");
            info.ArgumentList.Add(dialog.FileName);
            using var process = Process.Start(info) ?? throw new InvalidOperationException("Python başlatılamadı.");
            var stdoutTask = process.StandardOutput.ReadToEndAsync();
            var stderrTask = process.StandardError.ReadToEndAsync();
            await process.WaitForExitAsync();
            var stdout = await stdoutTask;
            var stderr = await stderrTask;
            if (process.ExitCode != 0) throw new InvalidOperationException(stderr);
            var reviewedFile = Path.Combine(folder, "revisit_reviewed.json");
            using var doc = JsonDocument.Parse(File.ReadAllText(reviewedFile));
            var candidates = doc.RootElement.GetProperty("candidates").EnumerateArray().ToList();
            int same = candidates.Count(c => c.GetProperty("review_decision").GetString() == "same_place");
            int different = candidates.Count(c => c.GetProperty("review_decision").GetString() == "different_place");
            int unsure = candidates.Count - same - different;
            currentRevisitReviewPath = reviewedFile;
            AnalysisText.Text += $"\nİnceleme: aynı yer {same}, farklı yer {different}, kararsız {unsure}.\nKararlar: {reviewedFile}";
            StatusText.Text = "İnceleme kararları doğrulandı ve kaydedildi; kapılar otomatik birleştirilmedi.";
        }
        catch (Exception ex) { MessageBox.Show("Kararlar içe aktarılamadı: " + ex.Message); }
        finally { ImportRevisitButton.IsEnabled = true; }
    }
    private void CancelAnalysis_Click(object sender, RoutedEventArgs e) => analysisCancellation?.Cancel();
    private static string? FindEngine()
    {
        var directory = new DirectoryInfo(AppContext.BaseDirectory);
        for (var i = 0; i < 7 && directory != null; i++, directory = directory.Parent)
        {
            var direct = Path.Combine(directory.FullName, "AI-Engine", "engine.py");
            if (File.Exists(direct)) return direct;
        }
        return null;
    }
    private void Play_Click(object sender, RoutedEventArgs e) { if (VideoPlayer.Source != null) { VideoPlayer.Play(); StatusText.Text = "Video oynatılıyor."; } }
    private void Pause_Click(object sender, RoutedEventArgs e) { VideoPlayer.Pause(); StatusText.Text = "Video duraklatıldı."; }
    private void Stop_Click(object sender, RoutedEventArgs e) { VideoPlayer.Stop(); StatusText.Text = "Video durduruldu."; }
    private void VideoPlayer_MediaFailed(object sender, ExceptionRoutedEventArgs e) => MessageBox.Show("Video açılamadı. Windows'ta bu video codec'i desteklenmiyor olabilir: " + e.ErrorException?.Message);
    private void WallMode_Click(object sender, RoutedEventArgs e) { mode = "wall"; start = null; ModeText.Text = "Duvar (iki nokta)"; }
    private void MarkerMode_Click(object sender, RoutedEventArgs e) { mode = "marker"; start = null; ModeText.Text = "İşaret (tek nokta)"; }
    private void DoorMode_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true) { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        if (DoorChoice.SelectedItem is not string) { MessageBox.Show("Önce mekân grafiğinden bir kapı seçin."); return; }
        mode = "door"; start = null; ModeText.Text = "Kapı (elle konumlandırma)";
        ShowSketch_Click(sender, e);
        StatusText.Text = "Seçilen kapının kroki üzerindeki konumuna tıklayın; bu ölçüm değildir.";
    }
    private async void LoadDoors_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true) { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        var path = latestMergedGraph ?? graphViewPath ?? SelectJson("Kapı kimliklerinin bulunduğu mekân grafiğini seçin");
        if (path == null) return;
        try
        {
            if (videoPath == null || !File.Exists(videoPath)) throw new InvalidDataException("Önce bu grafiğe ait kaynak videoyu seçin.");
            using var doc = JsonDocument.Parse(File.ReadAllText(path));
            var expected = doc.RootElement.GetProperty("source_video_sha256").GetString();
            var actual = Convert.ToHexString(await Task.Run(() => HashVideo(videoPath))).ToLowerInvariant();
            if (expected != actual) throw new InvalidDataException("Grafik başka bir kaynak videoya ait.");
            graphViewPath = path;
            PopulateDoorChoices(path);
            ShowSketch_Click(sender, e);
            StatusText.Text = "Kapılar yüklendi. Bir kapı seçip Kapı Konumlandır'a basın.";
        }
        catch (Exception ex) { MessageBox.Show("Kapılar yüklenemedi: " + ex.Message); }
    }
    private void PopulateDoorChoices(string graphPath)
    {
        if (new FileInfo(graphPath).Length > 5_000_000) throw new InvalidDataException("Grafik çok büyük.");
        using var doc = JsonDocument.Parse(File.ReadAllText(graphPath));
        var root = doc.RootElement;
        var ids = root.GetProperty("doors").EnumerateArray()
            .Select(d => d.GetProperty("id").GetString() ?? "").ToArray();
        if (ids.Length > 10000 || ids.Any(string.IsNullOrWhiteSpace) || ids.Distinct().Count() != ids.Length)
            throw new InvalidDataException("Kapı kimlikleri geçersiz.");
        var current = DoorChoice.SelectedItem as string;
        DoorChoice.ItemsSource = ids;
        DoorChoice.SelectedItem = current != null && ids.Contains(current) ? current : ids.FirstOrDefault();
    }
    private void SketchCanvas_MouseLeftButtonDown(object sender, MouseButtonEventArgs e)
    {
        var p = e.GetPosition(SketchCanvas);
        double zoom = ZoomFactor;
        double x = Math.Clamp((p.X / Math.Max(1, SketchCanvas.ActualWidth) - 0.5) / zoom + 0.5, 0, 1);
        double y = Math.Clamp((p.Y / Math.Max(1, SketchCanvas.ActualHeight) - 0.5) / zoom + 0.5, 0, 1);
        x = Snap(x); y = Snap(y);
        if (mode == "endpoint")
        {
            if (selectedIndex >= 0 && selectedEndpoint >= 0)
            {
                var wall = items[selectedIndex];
                RememberEdit();
                items[selectedIndex] = selectedEndpoint == 0
                    ? wall with { X1 = x, Y1 = y }
                    : wall with { X2 = x, Y2 = y };
                selectedIndex = -1; selectedEndpoint = -1;
                Redraw();
                StatusText.Text = "Duvar uç noktası değiştirildi. Geri Al kullanılabilir.";
                return;
            }
            double closest = 0.035;
            selectedIndex = -1; selectedEndpoint = -1;
            for (int i = 0; i < items.Count; i++)
            {
                if (items[i].Kind != "wall") continue;
                var wall = items[i];
                var d1 = Math.Sqrt(Math.Pow(x-wall.X1,2)+Math.Pow(y-wall.Y1,2));
                var d2 = Math.Sqrt(Math.Pow(x-wall.X2,2)+Math.Pow(y-wall.Y2,2));
                if (d1 < closest) { closest = d1; selectedIndex = i; selectedEndpoint = 0; }
                if (d2 < closest) { closest = d2; selectedIndex = i; selectedEndpoint = 1; }
            }
            Redraw();
            StatusText.Text = selectedIndex < 0
                ? "Duvar ucuna yakın tıklayın."
                : "Duvar ucu seçildi. Yeni konumuna tıklayın.";
            return;
        }
        if (mode == "select")
        {
            if (selectedIndex >= 0 && moveOrigin.HasValue)
            {
                var original = items[selectedIndex];
                double dx = x - moveOrigin.Value.X, dy = y - moveOrigin.Value.Y;
                var moved = original with { X1 = original.X1 + dx, Y1 = original.Y1 + dy,
                    X2 = original.X2 + dx, Y2 = original.Y2 + dy };
                if (new[] { moved.X1, moved.Y1, moved.X2, moved.Y2 }.Any(v => v < 0 || v > 1))
                { StatusText.Text = "Öğe kroki sınırlarının dışına taşınamaz."; return; }
                RememberEdit();
                openingUndoSnapshot = items.ToList();
                items[selectedIndex] = moved;
                selectedIndex = -1; moveOrigin = null;
                Redraw(); StatusText.Text = "Öğe taşındı. Geri Al ile eski konuma dönebilirsiniz.";
                return;
            }
            selectedIndex = FindNearestSketchItem(x, y);
            moveOrigin = selectedIndex >= 0 ? new Point(x, y) : null;
            Redraw();
            StatusText.Text = selectedIndex >= 0
                ? "Öğe seçildi. Yeni konumuna tıklayın veya Seçileni Sil'i kullanın."
                : "Yakında seçilebilecek bir çizim öğesi bulunamadı.";
            return;
        }
        if (mode == "opening")
        {
            try
            {
                // Manual schematic opening; no metric size is inferred from video.
                var best = FindNearestWall(x, y);
                if (best.index < 0 || best.distance > 0.035)
                { StatusText.Text = "Kapı boşluğu için duvara yakın bir noktaya tıklayın."; return; }
                RememberEdit();
                openingUndoSnapshot = items.ToList();
                var wall = items[best.index];
                const double fraction = 0.15;
                double half = fraction / 2;
                double t = Math.Clamp(best.t, half + 0.001, 1 - half - 0.001);
                double lx = wall.X1 + (wall.X2-wall.X1)*(t-half);
                double ly = wall.Y1 + (wall.Y2-wall.Y1)*(t-half);
                double rx = wall.X1 + (wall.X2-wall.X1)*(t+half);
                double ry = wall.Y1 + (wall.Y2-wall.Y1)*(t+half);
                items.RemoveAt(best.index);
                items.InsertRange(best.index, new [] {
                    new SketchItem("wall", wall.X1,wall.Y1,lx,ly),
                    new SketchItem("opening",lx,ly,rx,ry),
                    new SketchItem("wall",rx,ry,wall.X2,wall.Y2)
                });
                start = null; Redraw();
                StatusText.Text = "Kapı boşluğu eklendi (duvarın %15'i, şematik). Geri Al ile iptal edilebilir.";
            }
            catch (Exception ex) { MessageBox.Show("Kapı boşluğu eklenemedi: " + ex.Message); }
            return;
        }
        if (mode == "marker") { RememberEdit(); items.Add(new SketchItem("marker", x, y, x, y)); Redraw(); return; }
        if (mode == "door")
        {
            if (SpatialMemoryEnabled.IsChecked != true || DoorChoice.SelectedItem is not string id) return;
            RememberEdit();
            items.RemoveAll(i => i.Kind == "door" && i.DoorId == id);
            items.Add(new SketchItem("door", x, y, x, y, id));
            start = null; Redraw(); StatusText.Text = $"{id} elle yerleştirildi (şematik, ölçeksiz).";
            return;
        }
        if (start == null) { start = new Point(x, y); StatusText.Text = "Duvarın bitiş noktasını seçin."; }
        else { RememberEdit(); items.Add(new SketchItem("wall", start.Value.X, start.Value.Y, x, y)); start = null; Redraw(); StatusText.Text = "Duvar eklendi."; }
    }
    private int FindNearestSketchItem(double x, double y)
    {
        int selected = -1; double nearest = 0.035;
        for (int i = 0; i < items.Count; i++)
        {
            var item = items[i];
            if (item.Kind == "door" && SpatialMemoryEnabled.IsChecked != true) continue;
            double dx = item.X2 - item.X1, dy = item.Y2 - item.Y1;
            double length2 = dx * dx + dy * dy;
            double t = length2 < 1e-10 ? 0 :
                Math.Clamp(((x-item.X1)*dx + (y-item.Y1)*dy)/length2, 0, 1);
            double px = item.X1 + t*dx, py = item.Y1 + t*dy;
            double distance = Math.Sqrt((x-px)*(x-px) + (y-py)*(y-py));
            if (distance < nearest) { nearest = distance; selected = i; }
        }
        return selected;
    }
    private void EndpointMode_Click(object sender, RoutedEventArgs e)
    {
        mode = "endpoint"; start = null; selectedIndex = -1;
        selectedEndpoint = -1; moveOrigin = null;
        ModeText.Text = "Duvar Ucu";
        StatusText.Text = "Duvarın bir ucunu, sonra yeni konumunu seçin.";
        Redraw();
    }
    private void SelectMode_Click(object sender, RoutedEventArgs e)
    {
        mode = "select"; start = null; selectedIndex = -1; moveOrigin = null;
        ModeText.Text = "Seç / Taşı";
        StatusText.Text = "Öğeyi seçin, ardından yeni konumuna tıklayın.";
        Redraw();
    }
    private void DeleteSelected_Click(object sender, RoutedEventArgs e)
    {
        if (selectedIndex < 0 || selectedIndex >= items.Count)
        { StatusText.Text = "Önce Seç / Taşı ile bir öğe seçin."; return; }
        RememberEdit();
        openingUndoSnapshot = items.ToList();
        items.RemoveAt(selectedIndex);
        selectedIndex = -1; moveOrigin = null; Redraw();
        StatusText.Text = "Seçili öğe silindi. Geri Al ile kurtarabilirsiniz.";
    }
    private (int index, double t, double distance) FindNearestWall(double x, double y)
    {
        int index = -1; double bestT = 0, bestDistance = double.MaxValue;
        for (int i = 0; i < items.Count; i++)
        {
            var wall = items[i]; if (wall.Kind != "wall") continue;
            double dx = wall.X2-wall.X1, dy = wall.Y2-wall.Y1;
            double length2 = dx*dx + dy*dy; if (length2 < 1e-10) continue;
            double t = Math.Clamp(((x-wall.X1)*dx+(y-wall.Y1)*dy)/length2, 0, 1);
            double px = wall.X1 + t*dx, py = wall.Y1 + t*dy;
            double distance = Math.Sqrt((x-px)*(x-px)+(y-py)*(y-py));
            if (distance < bestDistance) { bestDistance = distance; bestT = t; index = i; }
        }
        return (index, bestT, bestDistance);
    }
    private void OpeningMode_Click(object sender, RoutedEventArgs e)
    { mode = "opening"; start = null; ModeText.Text = "Kapı boşluğu";
      StatusText.Text = "Kapı boşluğu için bir duvara tıklayın (şematik, ölçeksiz)."; }
    private void ZoomSlider_ValueChanged(object sender, RoutedPropertyChangedEventArgs<double> e)
    { if (SketchCanvas != null) Redraw(); }
    private void ResetZoom_Click(object sender, RoutedEventArgs e) => ZoomSlider.Value = 1;
    private void SwingToggle_Changed(object sender, RoutedEventArgs e)
    { if (SketchCanvas != null) Redraw(); }
    private void Redraw()
    {
        SketchCanvas.Children.Clear();
        double w = Math.Max(1, SketchCanvas.ActualWidth), h = Math.Max(1, SketchCanvas.ActualHeight);
        double zoom = ZoomFactor;
        double X(double n) => ((n - 0.5) * zoom + 0.5) * w;
        double Y(double n) => ((n - 0.5) * zoom + 0.5) * h;
        for (int itemIndex = 0; itemIndex < items.Count; itemIndex++)
        {
            var item = items[itemIndex];
            if (item.Kind == "wall")
                SketchCanvas.Children.Add(new Line { X1 = X(item.X1), Y1 = Y(item.Y1), X2 = X(item.X2), Y2 = Y(item.Y2), Stroke = itemIndex == selectedIndex ? Brushes.Orange : Brushes.Black, StrokeThickness = 5, StrokeStartLineCap = PenLineCap.Square, StrokeEndLineCap = PenLineCap.Square });
            else if (item.Kind == "opening")
            {
                // Opening is a gap, marked by a small dashed blue guide, not a physical measurement.
                var guide = new Line { X1 = X(item.X1), Y1 = Y(item.Y1), X2 = X(item.X2), Y2 = Y(item.Y2),
                    Stroke = itemIndex == selectedIndex ? Brushes.Orange : Brushes.SteelBlue, StrokeThickness = 1.5, StrokeDashArray = new DoubleCollection { 3, 3 } };
                SketchCanvas.Children.Add(guide);
                if (ShowDoorSwing?.IsChecked == true)
                {
                    // A schematic quarter-circle indicator only; hinge/swing is not inferred.
                    double ax = X(item.X1), ay = Y(item.Y1);
                    double bx = X(item.X2), by = Y(item.Y2);
                    double vx = bx-ax, vy = by-ay;
                    double r = Math.Sqrt(vx*vx + vy*vy);
                    if (r > 3)
                    {
                        double nx = -vy, ny = vx;
                        var arc = new PathGeometry();
                        var figure = new PathFigure { StartPoint = new Point(bx, by) };
                        figure.Segments.Add(new ArcSegment(new Point(ax+nx, ay+ny),
                            new Size(r, r), 0, false, SweepDirection.Clockwise, true));
                        arc.Figures.Add(figure);
                        SketchCanvas.Children.Add(new System.Windows.Shapes.Path {
                            Data = arc, Stroke = Brushes.SteelBlue, StrokeThickness = 1.4,
                            StrokeDashArray = new DoubleCollection { 2, 3 }, IsHitTestVisible = false });
                    }
                }
            }
            else if (item.Kind == "door")
            {
                if (SpatialMemoryEnabled.IsChecked != true) continue;
                var dot = new Ellipse { Width = 13, Height = 13, Fill = itemIndex == selectedIndex ? Brushes.Orange : Brushes.DodgerBlue,
                    Stroke = Brushes.Navy, StrokeThickness = 1.5 };
                Canvas.SetLeft(dot, X(item.X1)-6.5); Canvas.SetTop(dot, Y(item.Y1)-6.5);
                SketchCanvas.Children.Add(dot);
                var label = new TextBlock { Text = item.DoorId ?? "?", Foreground = Brushes.Navy,
                    FontWeight = FontWeights.Bold, FontSize = 12, IsHitTestVisible = false };
                Canvas.SetLeft(label, X(item.X1)+10); Canvas.SetTop(label, Y(item.Y1)-8);
                SketchCanvas.Children.Add(label);
            }
            else
            {
                var dot = new Ellipse { Width = 14, Height = 14, Fill = itemIndex == selectedIndex ? Brushes.Gold : Brushes.OrangeRed, Stroke = Brushes.Black, StrokeThickness = 1 };
                Canvas.SetLeft(dot, X(item.X1)-7); Canvas.SetTop(dot, Y(item.Y1)-7); SketchCanvas.Children.Add(dot);
            }
        }
    }
    private void SketchCanvas_SizeChanged(object sender, SizeChangedEventArgs e) => Redraw();
    private void Undo_Click(object sender, RoutedEventArgs e)
    {
        if (editHistory.Count == 0)
        { StatusText.Text = "Geri alınacak işlem yok."; return; }
        var previous = editHistory.Pop();
        items.Clear(); items.AddRange(previous);
        openingUndoSnapshot = null;
        selectedIndex = -1; selectedEndpoint = -1; moveOrigin = null;
        start = null; Redraw();
        StatusText.Text = "Son düzenleme geri alındı.";
    }
    private void Clear_Click(object sender, RoutedEventArgs e) { if (MessageBox.Show("Kroki temizlensin mi?", "Onay", MessageBoxButton.YesNo) == MessageBoxResult.Yes) { RememberEdit(); items.Clear(); openingUndoSnapshot = null; start = null; Redraw(); } }
    private async void Save_Click(object sender, RoutedEventArgs e)
    {
        var d = new SaveFileDialog { Filter = "AI Olay Yeri Projesi|*.aiok|Eski Kroki JSON|*.json", FileName = "proje.aiok" };
        if (d.ShowDialog() != true) return;
        var project = new SketchProject(3, videoPath, items.ToList(), frameMarks.ToList());
        try
        {
            if (Path.GetExtension(d.FileName).Equals(".json", StringComparison.OrdinalIgnoreCase))
                File.WriteAllText(d.FileName, JsonSerializer.Serialize(project, new JsonSerializerOptions { WriteIndented = true }));
            else
            {
                if (videoPath == null || !File.Exists(videoPath)) { MessageBox.Show(".aiok için kaynak video gerekli. Videoyu seçin veya eski JSON biçimini kullanın."); return; }
                var engine = FindEngine();
                if (engine == null) throw new FileNotFoundException("Python analiz motoru bulunamadı.");
                var archiveScript = Path.Combine(Path.GetDirectoryName(engine)!, "project_archive.py");
                var temp = Path.Combine(Path.GetTempPath(), "aiok-" + Guid.NewGuid().ToString("N"));
                Directory.CreateDirectory(temp);
                try
                {
                    var hash = Convert.ToHexString(await Task.Run(() => HashVideo(videoPath))).ToLowerInvariant();
                    var sketch = Path.Combine(temp, "sketch.json");
                    File.WriteAllText(sketch, JsonSerializer.Serialize(new { source_video_sha256 = hash, version = project.Version, videoPath = project.VideoPath, items = project.Items, frameMarks = project.FrameMarks }));
                    var args = new List<string> { "pack", d.FileName, "--video-sha256", hash,
                        "--spatial-memory", SpatialMemoryEnabled.IsChecked == true ? "on" : "off", "--sketch", sketch };
                    AppendArchiveComponent(args, "--spatial-graph", latestMergedGraph ?? graphViewPath, hash);
                    AppendArchiveComponent(args, "--door-review", currentDoorReviewPath, hash);
                    AppendArchiveComponent(args, "--merge-undo", latestUndoSnapshot, hash);
                    var revisit = currentRevisitReviewPath ?? (lastAnalysisPath == null ? null :
                        Path.Combine(Path.GetDirectoryName(lastAnalysisPath)!, "revisit_reviewed.json"));
                    AppendArchiveComponent(args, "--revisit-review", revisit, hash);
                    await RunArchiveTool(archiveScript, args.ToArray());
                }
                finally { Directory.Delete(temp, true); }
            }
            StatusText.Text = "Proje kaydedildi.";
        }
        catch (Exception ex) { MessageBox.Show("Proje kaydedilemedi: " + ex.Message); }
    }
    private static void AppendArchiveComponent(List<string> args, string flag, string? path, string hash)
    {
        if (path == null || !File.Exists(path)) return;
        if (new FileInfo(path).Length > 10_000_000)
            throw new InvalidDataException(flag + " dosyası çok büyük.");
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        if (!root.TryGetProperty("source_video_sha256", out var source) || source.GetString() != hash)
            throw new InvalidDataException(flag + " kaynak videosuyla eşleşmiyor. Proje eksik kaydedilmedi.");
        args.Add(flag); args.Add(path);
    }

    private async void Load_Click(object sender, RoutedEventArgs e)
    {
        var d = new OpenFileDialog { Filter = "AI Olay Yeri Projesi|*.aiok|Eski Kroki JSON|*.json" };
        if (d.ShowDialog() != true) return;
        string? temp = null;
        string? loadedGraph = null, loadedReview = null, loadedUndo = null, loadedRevisit = null;
        try
        {
            SketchProject? project;
            bool? memoryEnabled = null;
            if (Path.GetExtension(d.FileName).Equals(".aiok", StringComparison.OrdinalIgnoreCase))
            {
                var engine = FindEngine();
                if (engine == null) throw new FileNotFoundException("Python analiz motoru bulunamadı.");
                temp = Path.Combine(Path.GetTempPath(), "aiok-" + Guid.NewGuid().ToString("N"));
                await RunArchiveTool(Path.Combine(Path.GetDirectoryName(engine)!, "project_archive.py"), "unpack", d.FileName, temp);
                using var manifest = JsonDocument.Parse(File.ReadAllText(Path.Combine(temp, "manifest.json")));
                memoryEnabled = manifest.RootElement.GetProperty("spatial_memory_enabled").GetBoolean();
                using var doc = JsonDocument.Parse(File.ReadAllText(Path.Combine(temp, "sketch.json")));
                var root = doc.RootElement;
                var hash = manifest.RootElement.GetProperty("source_video_sha256").GetString();
                var candidatePath = root.TryGetProperty("videoPath", out var vp) ? vp.GetString() : null;
                if (candidatePath != null && File.Exists(candidatePath))
                {
                    var actual = Convert.ToHexString(await Task.Run(() => HashVideo(candidatePath))).ToLowerInvariant();
                    if (actual != hash) throw new InvalidDataException("Kaynak video SHA-256 uyuşmuyor.");
                }
                project = JsonSerializer.Deserialize<SketchProject>(JsonSerializer.Serialize(new {
                    Version = root.GetProperty("version").GetInt32(), VideoPath = candidatePath,
                    Items = root.GetProperty("items"), FrameMarks = root.GetProperty("frameMarks") }));
                // Keep extracted, SHA-256-verified optional parts beyond the temporary unpack directory.
                var storage = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData),
                    "AIOlayYeri", "OpenedProjects", Guid.NewGuid().ToString("N"));
                foreach (var name in new[] { "spatial_graph.json", "door_review.json", "merge_undo.json", "revisit_review.json" })
                {
                    var input = Path.Combine(temp, name);
                    if (!File.Exists(input)) continue;
                    Directory.CreateDirectory(storage);
                    var copy = Path.Combine(storage, name);
                    File.Copy(input, copy);
                    switch (name)
                    {
                        case "spatial_graph.json": loadedGraph = copy; break;
                        case "door_review.json": loadedReview = copy; break;
                        case "merge_undo.json": loadedUndo = copy; break;
                        case "revisit_review.json": loadedRevisit = copy; break;
                    }
                }
            }
            else project = JsonSerializer.Deserialize<SketchProject>(File.ReadAllText(d.FileName));
            if (project == null || (project.Version != 1 && project.Version != 2 && project.Version != 3) || project.Items == null || project.Items.Count > 100000 || project.Items.Any(i => (i.Kind != "wall" && i.Kind != "marker" && i.Kind != "door" && i.Kind != "opening") || (i.Kind == "door" && (string.IsNullOrWhiteSpace(i.DoorId) || i.DoorId.Length > 128 || i.X1 != i.X2 || i.Y1 != i.Y2)) || !Valid(i.X1) || !Valid(i.Y1) || !Valid(i.X2) || !Valid(i.Y2))) throw new InvalidDataException("Geçersiz kroki dosyası.");
            if (project.Version >= 2 && project.FrameMarks != null && (project.FrameMarks.Count > 100000 || project.FrameMarks.Any(m => !ValidMark(m)))) throw new InvalidDataException("Geçersiz kare işaretleri.");
            items.Clear(); items.AddRange(project.Items); editHistory.Clear(); openingUndoSnapshot = null; frameMarks.Clear();
            if (project.Version >= 2 && project.FrameMarks != null) frameMarks.AddRange(project.FrameMarks);
            if (memoryEnabled.HasValue) SpatialMemoryEnabled.IsChecked = memoryEnabled.Value;
            graphViewPath = loadedGraph; latestMergedGraph = loadedGraph;
            currentDoorReviewPath = loadedReview; latestUndoSnapshot = loadedUndo;
            currentRevisitReviewPath = loadedRevisit;
            RestoreSketchUndoFromSnapshot(loadedUndo);
            DoorChoice.ItemsSource = null;
            if (loadedGraph != null) PopulateDoorChoices(loadedGraph);
            lastAnalysisPath = null;
            RefreshMarks(); videoPath = project.VideoPath;
            VideoPlayer.Source = videoPath != null && File.Exists(videoPath) ? new Uri(Path.GetFullPath(videoPath)) : null;
            VideoText.Text = videoPath == null ? "Video seçilmedi" : Path.GetFileName(videoPath);
            start = null; mode = "wall"; GraphCanvas.Visibility = Visibility.Collapsed;
            SketchCanvas.Visibility = Visibility.Visible; Redraw();
            StatusText.Text = loadedGraph == null ? "Proje açıldı." :
                "Proje, kapı grafiği ve inceleme kayıtlarıyla birlikte açıldı.";
        }
        catch (Exception ex) { MessageBox.Show("Proje açılamadı: " + ex.Message); }
        finally { if (temp != null && Directory.Exists(temp)) Directory.Delete(temp, true); }
    }
    private static byte[] HashVideo(string path)
    {
        using var stream = File.OpenRead(path);
        return SHA256.HashData(stream);
    }
    private static async Task RunArchiveTool(string script, params string[] args)
    {
        var info = new ProcessStartInfo("python") { UseShellExecute = false, RedirectStandardError = true,
            RedirectStandardOutput = true, CreateNoWindow = true };
        info.ArgumentList.Add(script);
        foreach (var arg in args) info.ArgumentList.Add(arg);
        using var process = Process.Start(info) ?? throw new InvalidOperationException("Python başlatılamadı.");
        var stderr = process.StandardError.ReadToEndAsync();
        var stdout = process.StandardOutput.ReadToEndAsync();
        await process.WaitForExitAsync();
        if (process.ExitCode != 0) throw new InvalidDataException(await stderr + await stdout);
    }
    private static bool ValidMark(FrameMark m) => m.FrameIndex >= 0 && double.IsFinite(m.TimeSeconds) && m.TimeSeconds >= 0 && Valid(m.X) && Valid(m.Y) && m.Kind is "wall_hint" or "door_hint" or "object_hint" or "unknown" && (m.Note?.Length ?? 0) <= 180;
    private void RefreshMarks() => AnnotationList.ItemsSource = frameMarks.Select(m => new MarkView(m, $"{m.TimeSeconds:0.00} sn | {m.Kind} | {m.Note}")).ToList();
    private void ImportApprovedCandidates_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "Onaylanmış kroki adayları|*.json" };
        if (dialog.ShowDialog() != true) return;
        try
        {
            if (videoPath == null || !File.Exists(videoPath))
                throw new InvalidDataException("Önce adayların ait olduğu kaynak videoyu seçin.");
            if (new FileInfo(dialog.FileName).Length > 5_000_000)
                throw new InvalidDataException("Aday dosyası çok büyük.");
            using var doc = JsonDocument.Parse(File.ReadAllText(dialog.FileName));
            var root = doc.RootElement;
            if (root.GetProperty("schema_version").GetInt32() != 1 ||
                root.GetProperty("coordinate_system").GetString() != "normalized_schematic_xy" ||
                !root.GetProperty("not_a_measured_floorplan").GetBoolean())
                throw new InvalidDataException("Desteklenmeyen kroki önerisi formatı.");
            var expected = root.GetProperty("source_video_sha256").GetString();
            if (expected == null || expected.Length != 64 || !expected.All(Uri.IsHexDigit))
                throw new InvalidDataException("Video SHA-256 değeri geçersiz.");
            using (var stream = File.OpenRead(videoPath))
                if (!string.Equals(Convert.ToHexString(SHA256.HashData(stream)), expected, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Adaylar seçili videoya ait değil.");
            var nodes = root.GetProperty("items");
            if (nodes.ValueKind != JsonValueKind.Array || nodes.GetArrayLength() > 2000)
                throw new InvalidDataException("Geçersiz aday listesi.");
            var additions = new List<SketchItem>();
            var incomingIds = new HashSet<string>(StringComparer.Ordinal);
            foreach (var node in nodes.EnumerateArray())
            {
                if (!node.GetProperty("VerifiedByHuman").GetBoolean())
                    throw new InvalidDataException("Onaysız aday içe aktarılamaz.");
                var kind = node.GetProperty("Kind").GetString();
                if (kind is not ("wall" or "opening" or "marker"))
                    throw new InvalidDataException("Geçersiz aday türü.");
                var x1 = node.GetProperty("X1").GetDouble(); var y1 = node.GetProperty("Y1").GetDouble();
                var x2 = node.GetProperty("X2").GetDouble(); var y2 = node.GetProperty("Y2").GetDouble();
                if (!Valid(x1) || !Valid(y1) || !Valid(x2) || !Valid(y2) ||
                    (kind != "marker" && Math.Sqrt(Math.Pow(x2-x1,2)+Math.Pow(y2-y1,2)) < 1e-5))
                    throw new InvalidDataException("Aday koordinatları geçersiz.");
                var source = node.GetProperty("SourceVideoSha256").GetString();
                if (!string.Equals(source, expected, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("Adayın kaynak video kimliği uyuşmuyor.");
                var frames = node.GetProperty("SourceFrames");
                if (frames.ValueKind != JsonValueKind.Array || frames.GetArrayLength() == 0 || frames.GetArrayLength() > 100 ||
                    frames.EnumerateArray().Any(f => f.GetInt32() < 0))
                    throw new InvalidDataException("Kaynak kare referansı gerekli.");
                var candidateId = node.GetProperty("CandidateId").GetString();
                if (string.IsNullOrWhiteSpace(candidateId) || candidateId.Length > 64 ||
                    !candidateId.All(ch => char.IsAsciiLetterOrDigit(ch) || ch == '-' || ch == '_') ||
                    !incomingIds.Add(candidateId) || items.Any(i => i.CandidateId == candidateId))
                    throw new InvalidDataException("Aday kimliği geçersiz veya önceden içe aktarılmış.");
                additions.Add(new SketchItem(kind!, x1, y1, x2, y2, CandidateId: candidateId));
            }
            if (MessageBox.Show($"{additions.Count} insan onaylı şematik çizim öğesi eklensin mi? Bunlar gerçek ölçüm değildir.",
                "Adayları onayla", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
            RememberEdit(); items.AddRange(additions);
            Redraw();
            StatusText.Text = $"{additions.Count} onaylı şematik aday eklendi (ölçümsüz).";
        }
        catch (Exception ex) { MessageBox.Show("Aday içe aktarma başarısız: " + ex.Message); }
    }
    private void ImportAnnotations_Click(object sender, RoutedEventArgs e)
    {
        var dialog = new OpenFileDialog { Filter = "Kare işaretleri|*.json" };
        if (dialog.ShowDialog() != true) return;
        try
        {
            if (new FileInfo(dialog.FileName).Length > 10_000_000) throw new InvalidDataException("Dosya çok büyük.");
            using var doc = JsonDocument.Parse(File.ReadAllText(dialog.FileName));
            var root = doc.RootElement;
            if (root.GetProperty("schema_version").GetInt32() != 1 || root.GetProperty("coordinate_system").GetString() != "normalized_image_xy" || !root.GetProperty("not_a_floorplan").GetBoolean())
                throw new InvalidDataException("Desteklenmeyen işaret formatı.");
            if (videoPath == null || !File.Exists(videoPath)) throw new InvalidDataException("Önce işaretlerin ait olduğu videoyu seçin.");
            if (!root.TryGetProperty("source_video_sha256", out var hashNode) || hashNode.ValueKind != JsonValueKind.String)
                throw new InvalidDataException("Bu işaret dosyasında video kimliği yok. Videoyu yeniden analiz edip işaretleri dışa aktarın.");
            var expectedHash = hashNode.GetString();
            if (expectedHash == null || expectedHash.Length != 64 || !expectedHash.All(Uri.IsHexDigit))
                throw new InvalidDataException("Video kimliği geçersiz.");
            using (var stream = File.OpenRead(videoPath))
            {
                var actualHash = Convert.ToHexString(SHA256.HashData(stream));
                if (!string.Equals(actualHash, expectedHash, StringComparison.OrdinalIgnoreCase))
                    throw new InvalidDataException("İşaretler farklı bir videoya ait. İçe aktarma durduruldu.");
            }
            var frames = root.GetProperty("frames");
            var annotations = root.GetProperty("annotations");
            if (frames.ValueKind != JsonValueKind.Array || annotations.ValueKind != JsonValueKind.Array || annotations.GetArrayLength() > 100000)
                throw new InvalidDataException("Geçersiz işaret listesi.");
            var imported = new List<FrameMark>();
            foreach (var mark in annotations.EnumerateArray())
            {
                var m = new FrameMark(mark.GetProperty("frame_index").GetInt32(), mark.GetProperty("time_seconds").GetDouble(), mark.GetProperty("kind").GetString() ?? "", mark.GetProperty("x").GetDouble(), mark.GetProperty("y").GetDouble(), mark.TryGetProperty("note", out var note) ? note.GetString() ?? "" : "");
                if (!ValidMark(m) || m.FrameIndex >= frames.GetArrayLength()) throw new InvalidDataException("İşaret sınırları geçersiz.");
                var f = frames[m.FrameIndex];
                if (Math.Abs(f.GetProperty("time_seconds").GetDouble() - m.TimeSeconds) > .05) throw new InvalidDataException("İşaret ve kare zamanı eşleşmiyor.");
                imported.Add(m);
            }
            frameMarks.Clear(); frameMarks.AddRange(imported); RefreshMarks();
            StatusText.Text = $"{imported.Count} kare işareti içe aktarıldı (krokiye yansıtılmadı).";
        }
        catch (Exception ex) { MessageBox.Show("İçe aktarma başarısız: " + ex.Message); }
    }
    private void AnnotationList_SelectionChanged(object sender, SelectionChangedEventArgs e)
    {
        if (AnnotationList.SelectedItem is not MarkView entry || VideoPlayer.Source == null) return;
        VideoPlayer.Pause();
        try { VideoPlayer.Position = TimeSpan.FromSeconds(entry.Mark.TimeSeconds); StatusText.Text = $"Video {entry.Mark.TimeSeconds:0.00} saniyesine götürüldü. İşaret konumu görüntü üzerindedir."; }
        catch (Exception ex) { StatusText.Text = "Video zamanına gidilemedi: " + ex.Message; }
    }
    private string? graphViewPath;
    private string? latestMergedGraph;
    private string? latestUndoSnapshot;
    private string? currentDoorReviewPath;
    private string? currentRevisitReviewPath;
    private List<SketchItem>? sketchBeforeLastMerge;
    private List<SketchItem>? sketchAfterLastMerge;

    // Synced sketch is applied only if Python validates every door and placement.
    private async Task<List<SketchItem>> ReconcileSketchAsync(string mergedGraph)
    {
        if (videoPath == null || !File.Exists(videoPath))
            throw new InvalidDataException("Kapı konumlarını eşlemek için kaynak video seçilmiş olmalı.");
        var hash = Convert.ToHexString(await Task.Run(() => HashVideo(videoPath))).ToLowerInvariant();
        var folder = Path.Combine(Path.GetTempPath(), "aiok-sync-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(folder);
        try
        {
            var input = Path.Combine(folder, "sketch.json");
            var output = Path.Combine(folder, "synced.json");
            File.WriteAllText(input, JsonSerializer.Serialize(new { source_video_sha256 = hash, items = items.ToList() }));
            await RunModuleAsync("sketch_door_sync.py", input, mergedGraph, output);
            using var doc = JsonDocument.Parse(File.ReadAllText(output));
            var loaded = JsonSerializer.Deserialize<List<SketchItem>>(doc.RootElement.GetProperty("items").GetRawText());
            if (loaded == null || loaded.Count > 100000) throw new InvalidDataException("Geçersiz eşitlenmiş kroki.");
            return loaded;
        }
        finally { Directory.Delete(folder, true); }
    }

    private static bool IdenticalSketches(List<SketchItem>? a, List<SketchItem>? b) =>
        a != null && b != null && a.SequenceEqual(b);

    private void AddSketchUndoToSnapshot(string snapshotPath)
    {
        if (sketchBeforeLastMerge == null || sketchAfterLastMerge == null) return;
        using var doc = JsonDocument.Parse(File.ReadAllText(snapshotPath));
        var properties = JsonSerializer.Deserialize<Dictionary<string, JsonElement>>(doc.RootElement.GetRawText())!;
        // Keep snapshot structure intact; Python graph undo ignores these additional fields.
        var data = new Dictionary<string, object>();
        foreach (var entry in properties) data[entry.Key] = entry.Value;
        data["sketch_before"] = sketchBeforeLastMerge;
        data["sketch_after"] = sketchAfterLastMerge;
        File.WriteAllText(snapshotPath, JsonSerializer.Serialize(data, new JsonSerializerOptions { WriteIndented = true }));
    }

    private void RestoreSketchUndoFromSnapshot(string? path)
    {
        sketchBeforeLastMerge = null;
        sketchAfterLastMerge = null;
        if (path == null || !File.Exists(path)) return;
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        if (root.TryGetProperty("sketch_before", out var before) && root.TryGetProperty("sketch_after", out var after))
        {
            sketchBeforeLastMerge = JsonSerializer.Deserialize<List<SketchItem>>(before.GetRawText());
            sketchAfterLastMerge = JsonSerializer.Deserialize<List<SketchItem>>(after.GetRawText());
        }
    }

    private static string? SelectJson(string title)
    {
        var dialog = new OpenFileDialog { Title = title, Filter = "JSON|*.json" };
        return dialog.ShowDialog() == true ? dialog.FileName : null;
    }
    private static string? LocateEngineModule(string module)
    {
        var engine = FindEngine();
        if (engine == null) return null;
        var path = Path.Combine(Path.GetDirectoryName(engine)!, module);
        return File.Exists(path) ? path : null;
    }
    private static async Task RunModuleAsync(string module, params string[] args)
    {
        var script = LocateEngineModule(module) ?? throw new FileNotFoundException("Python modülü bulunamadı: " + module);
        var start = new ProcessStartInfo("python") { UseShellExecute = false, RedirectStandardOutput = true,
            RedirectStandardError = true, CreateNoWindow = true };
        start.ArgumentList.Add(script);
        foreach (var arg in args) start.ArgumentList.Add(arg);
        using var process = Process.Start(start) ?? throw new InvalidOperationException("Python başlatılamadı.");
        var output = process.StandardOutput.ReadToEndAsync();
        var error = process.StandardError.ReadToEndAsync();
        await process.WaitForExitAsync();
        if (process.ExitCode != 0) throw new InvalidDataException((await error).Trim() + " " + (await output).Trim());
    }
    private async void MergeDoors_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true) { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        var graph = latestMergedGraph ?? graphViewPath ?? SelectJson("Mekânsal grafik JSON dosyasını seçin");
        if (graph == null) return;
        var review = currentDoorReviewPath ?? SelectJson("Onaylanmış kapı inceleme JSON dosyasını seçin");
        if (review == null) return;
        try
        {
            using var doc = JsonDocument.Parse(File.ReadAllText(review));
            var candidates = doc.RootElement.GetProperty("door_reviews").EnumerateArray()
                .Where(r => r.GetProperty("decision").GetString() == "same_door" && r.GetProperty("status").GetString() == "confirmed_candidate")
                .Select(r => (Proposal: r.GetProperty("proposal_id").GetString()!, DoorA: r.GetProperty("door_a").GetString()!, DoorB: r.GetProperty("door_b").GetString()!)).ToList();
            if (candidates.Count != 1) throw new InvalidDataException("Bu ekranda yalnızca tek onaylı kapı çifti içeren inceleme dosyası desteklenir.");
            var candidate = candidates[0];
            if (MessageBox.Show($"{candidate.DoorA} ve {candidate.DoorB} birleştirilsin mi?\nKorunacak kimlik: {candidate.DoorA}\nKaynak dosya değiştirilmeyecek.", "Kapı birleştirme onayı", MessageBoxButton.YesNo, MessageBoxImage.Question) != MessageBoxResult.Yes) return;
            var folder = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "AIOlayYeri", "DoorMerges", DateTime.UtcNow.ToString("yyyyMMdd_HHmmss_fff"));
            Directory.CreateDirectory(folder);
            var merged = Path.Combine(folder, "merged_graph.json");
            var undo = Path.Combine(folder, "undo_snapshot.json");
            await RunModuleAsync("door_merge.py", graph, review, candidate.Proposal, candidate.DoorA, merged, undo);
            // A conflicting manual placement cancels UI application instead of silently deleting it.
            var synchronized = await ReconcileSketchAsync(merged);
            sketchBeforeLastMerge = items.ToList();
            sketchAfterLastMerge = synchronized.ToList();
            AddSketchUndoToSnapshot(undo);
            items.Clear(); items.AddRange(synchronized); Redraw();
            latestMergedGraph = merged; latestUndoSnapshot = undo; currentDoorReviewPath = review;
            graphViewPath = merged; PopulateDoorChoices(merged); ShowGraphFromFile(merged);
            StatusText.Text = $"Kapılar birleştirildi. Çıktı: {merged}";
            MessageBox.Show("Birleştirme tamamlandı. Orijinal dosya korundu. Mekân grafiği önizlemesinden sonucu görebilirsiniz.");
        }
        catch (Exception ex) { MessageBox.Show("Birleştirme yapılamadı: " + ex.Message); }
    }
    private async void UndoDoorMerge_Click(object sender, RoutedEventArgs e)
    {
        if (latestMergedGraph == null || latestUndoSnapshot == null) { MessageBox.Show("Bu oturumda geri alınacak birleştirme bulunamadı."); return; }
        try
        {
            if (!IdenticalSketches(items, sketchAfterLastMerge))
                throw new InvalidDataException("Kroki birleştirmeden sonra değişti; eski çizimi üzerine yazmamak için geri alma engellendi.");
            var restored = Path.Combine(Path.GetDirectoryName(latestMergedGraph)!, "restored_graph.json");
            await RunModuleAsync("door_merge_undo.py", latestMergedGraph, latestUndoSnapshot, restored);
            items.Clear(); items.AddRange(sketchBeforeLastMerge!); Redraw();
            latestMergedGraph = restored; latestUndoSnapshot = null;
            sketchBeforeLastMerge = null; sketchAfterLastMerge = null;
            graphViewPath = restored; PopulateDoorChoices(restored); ShowGraphFromFile(restored);
            StatusText.Text = "Birleştirme geri alındı. Önceki grafik ayrı dosyaya kaydedildi.";
        }
        catch (Exception ex) { MessageBox.Show("Geri alma başarısız: " + ex.Message); }
    }
    private async void PreviewGraph_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true) { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        var graph = latestMergedGraph ?? SelectJson("Önizlenecek mekân grafiğini seçin");
        if (graph == null) return;
        try
        {
            var svg = Path.Combine(Path.GetTempPath(), "AI-OlayYeri-" + Guid.NewGuid().ToString("N") + ".svg");
            await RunModuleAsync("spatial_preview.py", graph, svg);
            Process.Start(new ProcessStartInfo(svg) { UseShellExecute = true });
            StatusText.Text = "Mekân grafiği SVG önizlemesi açıldı. Bu gerçek ölçülü kroki değildir.";
        }
        catch (Exception ex) { MessageBox.Show("Önizleme başarısız: " + ex.Message); }
    }

    // v2.7: Schematic room graph is rendered INSIDE WPF, separately from editable measured sketch.
    private void ShowGraph_Click(object sender, RoutedEventArgs e)
    {
        if (SpatialMemoryEnabled.IsChecked != true) { MessageBox.Show("Mekânsal hafıza kapalı."); return; }
        var path = latestMergedGraph ?? graphViewPath ?? SelectJson("Mekân grafiği JSON dosyasını seçin");
        if (path != null) ShowGraphFromFile(path);
    }
    private void ShowSketch_Click(object sender, RoutedEventArgs e)
    {
        GraphCanvas.Visibility = Visibility.Collapsed;
        SketchCanvas.Visibility = Visibility.Visible;
        StatusText.Text = "Düzenlenebilir kroki: kapı konumları elle belirlenir; metre cinsinden ölçüm değildir.";
    }
    private void GraphCanvas_SizeChanged(object sender, SizeChangedEventArgs e)
    {
        if (GraphCanvas.Visibility == Visibility.Visible && graphViewPath != null)
            try { RenderGraph(graphViewPath); } catch (Exception ex) { StatusText.Text = "Grafik yenilenemedi: " + ex.Message; }
    }
    private void ShowGraphFromFile(string path)
    {
        try
        {
            if (SpatialMemoryEnabled.IsChecked != true) throw new InvalidDataException("Mekânsal hafıza kapalı.");
            RenderGraph(path);
            graphViewPath = path;
            PopulateDoorChoices(path);
            SketchCanvas.Visibility = Visibility.Collapsed;
            GraphCanvas.Visibility = Visibility.Visible;
            StatusText.Text = "Şematik mekân grafiği (ölçeksiz). Duvar/kapı konumları gerçek koordinat değildir.";
        }
        catch (Exception ex) { MessageBox.Show("Grafik gösterilemedi: " + ex.Message); }
    }
    private void RenderGraph(string path)
    {
        if (new FileInfo(path).Length > 5_000_000) throw new InvalidDataException("Grafik dosyası çok büyük.");
        using var doc = JsonDocument.Parse(File.ReadAllText(path));
        var root = doc.RootElement;
        if (root.GetProperty("spatial_memory_enabled").GetBoolean() != true)
            throw new InvalidDataException("Grafik mekânsal hafıza kapalıyken oluşturulmuş.");
        var rooms = root.GetProperty("rooms").EnumerateArray().ToArray();
        var doors = root.GetProperty("doors").EnumerateArray().ToArray();
        if (rooms.Length > 100 || doors.Length > 300) throw new InvalidDataException("Grafik görüntüleme sınırı aşıldı.");
        var ids = rooms.Select(r => r.GetProperty("id").GetString() ?? "").ToArray();
        if (ids.Any(string.IsNullOrWhiteSpace) || ids.Distinct().Count() != ids.Length)
            throw new InvalidDataException("Geçersiz oda kimlikleri.");
        var edges = doors.Select(d => (Id: d.GetProperty("id").GetString() ?? "", A: d.GetProperty("room_a").GetString() ?? "", B: d.GetProperty("room_b").GetString() ?? "")).ToArray();
        if (edges.Any(d => !ids.Contains(d.A) || !ids.Contains(d.B) || d.A == d.B))
            throw new InvalidDataException("Kapı bağlantısı geçersiz.");
        GraphCanvas.Children.Clear();
        var w = Math.Max(420, GraphCanvas.ActualWidth), h = Math.Max(240, GraphCanvas.ActualHeight);
        AddGraphText("ŞEMATİK MEKÂN GRAFİĞİ — ÖLÇEKSİZ", 16, 13, Brushes.White, 15);
        var centerX = w * .5; var centerY = h * .51;
        var radius = Math.Max(45, Math.Min(w * .31, h * .30));
        var positions = new Dictionary<string, Point>();
        for (int i = 0; i < rooms.Length; i++)
        {
            var angle = 2 * Math.PI * i / Math.Max(rooms.Length, 1) - Math.PI / 2;
            positions[ids[i]] = new Point(centerX + radius * Math.Cos(angle), centerY + radius * Math.Sin(angle));
        }
        foreach (var edge in edges)
        {
            var a = positions[edge.A]; var b = positions[edge.B];
            GraphCanvas.Children.Add(new Line { X1=a.X, Y1=a.Y, X2=b.X, Y2=b.Y, Stroke=Brushes.DeepSkyBlue, StrokeThickness=3 });
            AddGraphText(edge.Id, (a.X+b.X)/2-18, (a.Y+b.Y)/2-18, Brushes.LightGoldenrodYellow, 11);
        }
        for (int i = 0; i < rooms.Length; i++)
        {
            var pt = positions[ids[i]];
            var node = new Ellipse { Width=54, Height=54, Fill=new SolidColorBrush(Color.FromRgb(30,58,95)), Stroke=Brushes.LightSkyBlue, StrokeThickness=2 };
            Canvas.SetLeft(node, pt.X-27); Canvas.SetTop(node, pt.Y-27); GraphCanvas.Children.Add(node);
            var label = rooms[i].TryGetProperty("label", out var l) && l.ValueKind == JsonValueKind.String ? l.GetString() : ids[i];
            AddGraphText(label ?? ids[i], pt.X-34, pt.Y+30, Brushes.White, 12);
        }
        AddGraphText($"{rooms.Length} mekân • {doors.Length} kapı bağlantısı • düzenlenebilir kroki değildir", 15, h-30, Brushes.LightGray, 12);
    }
    private void AddGraphText(string value, double x, double y, Brush brush, double size)
    {
        var block = new TextBlock { Text = value.Length > 90 ? value[..90] : value, Foreground = brush, FontSize = size, IsHitTestVisible = false };
        Canvas.SetLeft(block, x); Canvas.SetTop(block, y); GraphCanvas.Children.Add(block);
    }

    private static bool Valid(double n) => double.IsFinite(n) && n >= 0 && n <= 1;
    private void Export_Click(object sender, RoutedEventArgs e)
    {
        var d = new SaveFileDialog { Filter = "PNG|*.png", FileName = "kroki.png" };
        if (d.ShowDialog() != true) return;
        var w = (int)Math.Max(1, SketchCanvas.ActualWidth); var h = (int)Math.Max(1, SketchCanvas.ActualHeight);
        var bitmap = new RenderTargetBitmap(w, h, 96, 96, PixelFormats.Pbgra32);
        bitmap.Render(SketchCanvas);
        using var fs = File.Create(d.FileName);
        var encoder = new PngBitmapEncoder(); encoder.Frames.Add(BitmapFrame.Create(bitmap)); encoder.Save(fs);
        StatusText.Text = "PNG kaydedildi.";
    }
}
public record SketchItem(string Kind, double X1, double Y1, double X2, double Y2, string? DoorId = null, string? CandidateId = null);
public record FrameMark(int FrameIndex, double TimeSeconds, string Kind, double X, double Y, string Note);
public record MarkView(FrameMark Mark, string Display);
public record SketchProject(int Version, string? VideoPath, List<SketchItem> Items, List<FrameMark>? FrameMarks = null);
