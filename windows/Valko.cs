// Valko.exe : la fenêtre Windows de Valko.
//
// Elle démarre le serveur Python local sans console, affiche l'interface avec WebView2
// (le moteur web de Windows) et arrête le serveur quand on la ferme.
// Compilé sur le PC par scripts/build_app.ps1 avec le compilateur fourni par Windows,
// qui s'arrête à C# 5.
using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Runtime.Versioning;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("Valko")]
[assembly: AssemblyProduct("Valko")]
[assembly: AssemblyDescription("Valko")]
[assembly: AssemblyVersion("1.0.0.0")]
[assembly: TargetFramework(".NETFramework,Version=v4.6.2")]

namespace Valko
{
    internal static class Program
    {
        private const string InstanceName = "Local\\ValkoApp";

        [STAThread]
        private static void Main()
        {
            bool first;
            using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, InstanceName, out first))
            {
                if (!first)
                {
                    // Already open: bring its window back instead of opening a second one.
                    Native.AllowSetForegroundWindow(-1);
                    show.Set();
                    return;
                }
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                using (var window = new MainWindow())
                {
                    RegisteredWaitHandle wait = null;
                    window.HandleCreated += delegate
                    {
                        if (wait != null) return;
                        wait = ThreadPool.RegisterWaitForSingleObject(show, delegate
                        {
                            try { window.BeginInvoke((Action)window.BringBack); }
                            catch (InvalidOperationException) { }
                        }, null, Timeout.Infinite, false);
                    };
                    Application.Run(window);
                    if (wait != null) wait.Unregister(null);
                }
            }
        }
    }

    /// <summary>The local Python server: started, found again, and stopped.</summary>
    internal sealed class Server
    {
        public const string Url = "http://127.0.0.1:8080";
        private const int StartSeconds = 120;
        private readonly string root;
        private readonly string data;
        private readonly object logLock = new object();
        private StreamWriter log;
        private Process process;

        public Server(string root)
        {
            this.root = root;
            string configured = Environment.GetEnvironmentVariable("JARVIS_DATA_DIR");
            data = string.IsNullOrEmpty(configured) ? Path.Combine(root, ".data") : Path.GetFullPath(Path.Combine(root, configured));
        }

        public string LogFile { get { return Path.Combine(data, "valko.log"); } }

        private string PidFile { get { return Path.Combine(data, "valko-app.pid"); } }

        /// <summary>True when the server started here is known to be closed.</summary>
        public bool Stopped
        {
            get { return process != null && process.HasExited; }
        }

        /// <summary>True while update.ps1 downloads and installs a new version.</summary>
        public bool Updating
        {
            get
            {
                try
                {
                    string file = Path.Combine(data, "update-status.json");
                    // An update cut off by a power failure must not block Valko forever.
                    return DateTime.UtcNow - File.GetLastWriteTimeUtc(file) < TimeSpan.FromMinutes(30)
                        && Regex.IsMatch(File.ReadAllText(file), "\"state\"\\s*:\\s*\"running\"");
                }
                catch (IOException) { return false; }
                catch (UnauthorizedAccessException) { return false; }
            }
        }

        public static string RunningVersion()
        {
            try
            {
                var request = (HttpWebRequest)WebRequest.Create(Url + "/health");
                request.Proxy = null;
                request.Timeout = 3000;
                using (var response = request.GetResponse())
                using (var reader = new StreamReader(response.GetResponseStream()))
                {
                    Match match = Regex.Match(reader.ReadToEnd(), "\"version\"\\s*:\\s*\"([^\"]+)\"");
                    return match.Success ? match.Groups[1].Value : null;
                }
            }
            catch (WebException) { return null; }
            catch (IOException) { return null; }
        }

        private string InstalledVersion()
        {
            string text = File.ReadAllText(Path.Combine(root, "src", "jarvis", "__init__.py"));
            return Regex.Match(text, "__version__ = \"([^\"]+)\"").Groups[1].Value;
        }

        /// <summary>Blocks until the interface answers. Throws a sentence for the user otherwise.</summary>
        public void Start()
        {
            string installed = InstalledVersion();
            if (RunningVersion() == installed)
            {
                Adopt();
                return;
            }
            string python = Path.Combine(root, ".venv", "Scripts", "python.exe");
            if (!File.Exists(python))
                throw new InvalidOperationException("L'installation de Valko est incomplète. Relancez la commande d'installation dans PowerShell.");
            FreePort();

            Directory.CreateDirectory(data);
            lock (logLock)
            {
                if (log != null) log.Dispose();
                log = new StreamWriter(new FileStream(LogFile, FileMode.Create, FileAccess.Write, FileShare.ReadWrite), new UTF8Encoding(false));
                log.AutoFlush = true;
            }
            var start = Hidden(python, "-m jarvis.interfaces.web --host 127.0.0.1 --port 8080");
            start.EnvironmentVariables["JARVIS_HOST"] = "127.0.0.1";
            start.EnvironmentVariables["JARVIS_PORT"] = "8080";
            start.EnvironmentVariables["JARVIS_APP"] = "1";
            start.EnvironmentVariables["PYTHONIOENCODING"] = "utf-8";
            start.EnvironmentVariables["PYTHONUNBUFFERED"] = "1";
            start.EnvironmentVariables["PATH"] = CurrentPath();
            start.RedirectStandardOutput = true;
            start.RedirectStandardError = true;
            start.StandardOutputEncoding = Encoding.UTF8;
            start.StandardErrorEncoding = Encoding.UTF8;
            process = new Process { StartInfo = start };
            process.OutputDataReceived += WriteLog;
            process.ErrorDataReceived += WriteLog;
            process.Start();
            process.BeginOutputReadLine();
            process.BeginErrorReadLine();
            File.WriteAllText(PidFile, process.Id + "|" + process.StartTime.Ticks);

            DateTime end = DateTime.UtcNow.AddSeconds(StartSeconds);
            while (DateTime.UtcNow < end)
            {
                if (process.HasExited)
                    throw new InvalidOperationException("Valko s'est arrêté pendant son démarrage. Le journal donne la raison.");
                if (RunningVersion() != null) return;
                Thread.Sleep(250);
            }
            Stop();
            throw new InvalidOperationException("Valko met trop de temps à démarrer. Le journal donne plus de détails.");
        }

        /// <summary>A server left by a window that was killed belongs to this one.</summary>
        private void Adopt()
        {
            try
            {
                string[] saved = File.ReadAllText(PidFile).Split('|');
                Process found = Process.GetProcessById(int.Parse(saved[0]));
                if (found.StartTime.Ticks == long.Parse(saved[1])) process = found;
            }
            catch (Exception)
            {
                // Started from a console: closing this window leaves it open.
                process = null;
            }
        }

        private void FreePort()
        {
            string script = Path.Combine(root, "scripts", "start_jarvis.ps1");
            var start = Hidden("powershell.exe", "-NoProfile -ExecutionPolicy Bypass -File \"" + script + "\" -FreePort");
            // Only when something listens: starting PowerShell takes seconds on a slow PC.
            if (!PortTaken()) return;
            using (Process free = Process.Start(start))
            {
                if (!free.WaitForExit(60000) || free.ExitCode != 0)
                    throw new InvalidOperationException("Un autre programme utilise le port 8080, dont Valko a besoin. Fermez-le, puis réessayez.");
            }
        }

        private static bool PortTaken()
        {
            foreach (IPEndPoint point in System.Net.NetworkInformation.IPGlobalProperties.GetIPGlobalProperties().GetActiveTcpListeners())
                if (point.Port == 8080) return true;
            return false;
        }

        public void Stop()
        {
            if (process == null) return;
            if (!process.HasExited)
            {
                // The whole tree: python.exe of a virtual environment starts the real one.
                using (Process kill = Process.Start(Hidden("taskkill.exe", "/PID " + process.Id + " /T /F")))
                    kill.WaitForExit(5000);
            }
            try { File.Delete(PidFile); }
            catch (IOException) { }
        }

        private ProcessStartInfo Hidden(string file, string arguments)
        {
            return new ProcessStartInfo(file, arguments)
            {
                WorkingDirectory = root,
                UseShellExecute = false,
                CreateNoWindow = true
            };
        }

        /// <summary>A program installed after the session was opened is only in the registry.</summary>
        private static string CurrentPath()
        {
            var entries = new List<string>((Environment.GetEnvironmentVariable("PATH") ?? "").Split(';'));
            foreach (EnvironmentVariableTarget target in new[] { EnvironmentVariableTarget.Machine, EnvironmentVariableTarget.User })
                foreach (string entry in (Environment.GetEnvironmentVariable("PATH", target) ?? "").Split(';'))
                    if (entry.Length > 0 && !entries.Contains(entry)) entries.Add(entry);
            return string.Join(";", entries.ToArray());
        }

        private void WriteLog(object sender, DataReceivedEventArgs line)
        {
            if (line.Data == null) return;
            lock (logLock)
            {
                try { log.WriteLine(line.Data); }
                catch (ObjectDisposedException) { }
                catch (IOException) { }
            }
        }
    }

    internal sealed class MainWindow : Form
    {
        private static readonly Color Night = Color.FromArgb(7, 10, 24);
        private static readonly Color Soft = Color.FromArgb(190, 200, 226);
        private readonly string settings = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Valko");
        private readonly Server server;
        private readonly Label title = new Label();
        private readonly Label message = new Label();
        private readonly Button retry = new Button();
        private readonly Button journal = new Button();
        private readonly Panel cover = new Panel();
        private readonly System.Windows.Forms.Timer watch = new System.Windows.Forms.Timer();
        private WebView2 view;
        private bool withoutWebView;

        public MainWindow()
        {
            string app = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
            server = new Server(Path.GetDirectoryName(app));

            Text = "Valko";
            Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
            BackColor = Night;
            AutoScaleMode = AutoScaleMode.None;
            StartPosition = FormStartPosition.CenterScreen;
            MinimumSize = new Size(900, 600);
            Size area = Screen.PrimaryScreen.WorkingArea.Size;
            Size = new Size(Math.Min(1360, area.Width), Math.Min(860, area.Height));
            RestorePlacement();
            BuildCover();
            watch.Interval = 2000;
            watch.Tick += Watch;
        }

        private void BuildCover()
        {
            float scale;
            using (Graphics screen = CreateGraphics()) scale = screen.DpiX / 96f;
            Func<int, int> px = delegate(int value) { return (int)(value * scale); };
            cover.Dock = DockStyle.Fill;
            cover.BackColor = Night;
            var logo = new PictureBox { SizeMode = PictureBoxSizeMode.Zoom, Size = new Size(px(112), px(112)) };
            using (Stream image = Assembly.GetExecutingAssembly().GetManifestResourceStream("valko.png"))
                if (image != null) logo.Image = new Bitmap(image);
            title.Font = new Font("Segoe UI Semibold", 20f);
            title.ForeColor = Color.White;
            message.Font = new Font("Segoe UI", 11f);
            message.ForeColor = Soft;
            foreach (Label label in new[] { title, message })
            {
                label.TextAlign = ContentAlignment.MiddleCenter;
                label.UseMnemonic = false;
            }
            retry.Text = "Réessayer";
            retry.Click += delegate { Open(); };
            journal.Text = "Ouvrir le journal";
            journal.Click += delegate
            {
                if (File.Exists(server.LogFile)) Process.Start("notepad.exe", "\"" + server.LogFile + "\"");
            };
            foreach (Button item in new[] { retry, journal })
            {
                item.FlatStyle = FlatStyle.Flat;
                item.FlatAppearance.BorderColor = Color.FromArgb(70, 90, 150);
                item.ForeColor = Color.White;
                item.BackColor = Color.FromArgb(22, 30, 60);
                item.Font = new Font("Segoe UI", 10f);
                item.Size = new Size(px(170), px(40));
                item.Visible = false;
            }
            cover.Controls.AddRange(new Control[] { logo, title, message, retry, journal });
            cover.Layout += delegate
            {
                int middle = cover.ClientSize.Width / 2;
                int top = Math.Max(px(20), cover.ClientSize.Height / 2 - px(170));
                logo.Location = new Point(middle - logo.Width / 2, top);
                title.SetBounds(20, logo.Bottom + px(18), cover.ClientSize.Width - 40, title.Font.Height + px(12));
                message.SetBounds(40, title.Bottom + px(4), cover.ClientSize.Width - 80, message.Font.Height * 3);
                retry.Location = new Point(middle - retry.Width - px(8), message.Bottom + px(12));
                journal.Location = new Point(middle + px(8), message.Bottom + px(12));
            };
            Controls.Add(cover);
        }

        private void ShowCover(string heading, string text, bool failed)
        {
            title.Text = heading;
            message.Text = text;
            retry.Visible = journal.Visible = failed;
            cover.Visible = true;
            cover.BringToFront();
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            int dark = 1;
            // Dark title bar. Older versions of Windows 10 ignore it.
            try { Native.DwmSetWindowAttribute(Handle, 20, ref dark, 4); }
            catch (DllNotFoundException) { }
            catch (EntryPointNotFoundException) { }
        }

        protected override void OnShown(EventArgs e)
        {
            base.OnShown(e);
            Open();
        }

        private async void Open()
        {
            watch.Stop();
            ShowCover("Valko", "Démarrage en cours…", false);
            try
            {
                if (server.Updating && Server.RunningVersion() == null)
                {
                    ShowCover("Mise à jour en cours", "Valko s'ouvrira tout seul dans quelques minutes.", false);
                    while (server.Updating) await Task.Delay(1000);
                }
                Task start = Task.Run((Action)server.Start);
                // Both at once: the web engine also takes a moment on a slow PC.
                if (view == null && !withoutWebView) await CreateView();
                await start;
                if (withoutWebView)
                {
                    Process.Start(Server.Url);
                    ShowCover("Valko est ouvert dans votre navigateur", "Le composant WebView2 de Windows manque sur ce PC. Gardez cette fenêtre : la fermer arrête Valko.", false);
                }
                else view.CoreWebView2.Navigate(Server.Url + "/");
                watch.Start();
            }
            catch (Exception error)
            {
                if (IsDisposed) return;
                ShowCover("Valko n'a pas démarré", error.Message, true);
            }
        }

        private async Task CreateView()
        {
            var created = new WebView2 { Dock = DockStyle.Fill, DefaultBackgroundColor = Night };
            Controls.Add(created);
            cover.BringToFront();
            try
            {
                CoreWebView2Environment environment = await CoreWebView2Environment.CreateAsync(null, Path.Combine(settings, "WebView2"));
                await created.EnsureCoreWebView2Async(environment);
            }
            catch (WebView2RuntimeNotFoundException)
            {
                Controls.Remove(created);
                created.Dispose();
                withoutWebView = true;
                return;
            }
            view = created;
            CoreWebView2 core = view.CoreWebView2;
            core.Settings.AreDevToolsEnabled = false;
            core.Settings.IsStatusBarEnabled = false;
            core.NavigationStarting += delegate(object sender, CoreWebView2NavigationStartingEventArgs e)
            {
                if (IsValko(e.Uri)) return;
                e.Cancel = true;
                OpenOutside(e.Uri);
            };
            core.NewWindowRequested += delegate(object sender, CoreWebView2NewWindowRequestedEventArgs e)
            {
                e.Handled = true;
                OpenOutside(e.Uri);
            };
            core.PermissionRequested += delegate(object sender, CoreWebView2PermissionRequestedEventArgs e)
            {
                if (e.PermissionKind == CoreWebView2PermissionKind.Microphone && IsValko(e.Uri))
                    e.State = CoreWebView2PermissionState.Allow;
            };
            core.WebMessageReceived += delegate(object sender, CoreWebView2WebMessageReceivedEventArgs e)
            {
                if (IsValko(e.Source) && e.WebMessageAsJson == "\"dictate\"") Native.OpenWindowsDictation();
            };
            core.NavigationCompleted += delegate(object sender, CoreWebView2NavigationCompletedEventArgs e)
            {
                if (!e.IsSuccess) return;
                cover.Visible = false;
                view.Focus();
            };
            core.ProcessFailed += delegate(object sender, CoreWebView2ProcessFailedEventArgs e)
            {
                if (e.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) core.Reload();
            };
        }

        private static bool IsValko(string address)
        {
            Uri uri;
            return Uri.TryCreate(address, UriKind.Absolute, out uri)
                && uri.GetLeftPart(UriPartial.Authority) == Server.Url;
        }

        /// <summary>Web pages belong in the usual browser. Nothing else may be started from here.</summary>
        private static void OpenOutside(string address)
        {
            Uri uri;
            if (!Uri.TryCreate(address, UriKind.Absolute, out uri)) return;
            if (uri.Scheme != Uri.UriSchemeHttp && uri.Scheme != Uri.UriSchemeHttps) return;
            try { Process.Start(uri.AbsoluteUri); }
            catch (System.ComponentModel.Win32Exception) { }
        }

        private void Watch(object sender, EventArgs e)
        {
            // During an update, the page follows it and update.ps1 opens the new window.
            if (!server.Stopped || server.Updating) return;
            watch.Stop();
            ShowCover("Valko s'est arrêté", "Vos conversations et vos réglages sont gardés.", true);
        }

        public void BringBack()
        {
            if (WindowState == FormWindowState.Minimized) Native.ShowWindow(Handle, 9);
            Activate();
            Native.SetForegroundWindow(Handle);
        }

        protected override void OnResize(EventArgs e)
        {
            base.OnResize(e);
            // A minimized page stops its animations and leaves the processor to the model.
            if (view != null) view.Visible = WindowState != FormWindowState.Minimized;
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            base.OnFormClosing(e);
            if (e.Cancel) return;
            watch.Stop();
            SavePlacement();
            Hide();
            // update.ps1 was started by the server: stopping it now would cut the installation.
            if (!server.Updating) server.Stop();
        }

        private string PlacementFile { get { return Path.Combine(settings, "window.txt"); } }

        private void RestorePlacement()
        {
            try
            {
                string[] parts = File.ReadAllText(PlacementFile).Split(',');
                var bounds = new Rectangle(int.Parse(parts[0]), int.Parse(parts[1]), int.Parse(parts[2]), int.Parse(parts[3]));
                // The screen it was on may be unplugged.
                if (Screen.FromRectangle(bounds).WorkingArea.IntersectsWith(bounds))
                {
                    StartPosition = FormStartPosition.Manual;
                    Bounds = bounds;
                }
                if (parts[4] == "1") WindowState = FormWindowState.Maximized;
            }
            catch (Exception)
            {
                // First start, or an unreadable file: the default size is kept.
            }
        }

        private void SavePlacement()
        {
            try
            {
                Rectangle bounds = WindowState == FormWindowState.Normal ? Bounds : RestoreBounds;
                Directory.CreateDirectory(settings);
                File.WriteAllText(PlacementFile, string.Join(",", bounds.X, bounds.Y, bounds.Width, bounds.Height,
                    WindowState == FormWindowState.Maximized ? 1 : 0));
            }
            catch (IOException) { }
            catch (UnauthorizedAccessException) { }
        }
    }

    internal static class Native
    {
        private const byte WindowsKey = 0x5B;
        private const byte HKey = 0x48;
        private const uint KeyUp = 2;

        [DllImport("user32.dll")]
        public static extern bool AllowSetForegroundWindow(int processId);

        [DllImport("user32.dll")]
        public static extern bool SetForegroundWindow(IntPtr window);

        [DllImport("user32.dll")]
        public static extern bool ShowWindow(IntPtr window, int command);

        [DllImport("user32.dll")]
        private static extern void keybd_event(byte key, byte scan, uint flags, UIntPtr extra);

        [DllImport("dwmapi.dll")]
        public static extern int DwmSetWindowAttribute(IntPtr window, int attribute, ref int value, int size);

        /// <summary>Windows + H: the free dictation of Windows, which types in the focused field.</summary>
        public static void OpenWindowsDictation()
        {
            keybd_event(WindowsKey, 0, 0, UIntPtr.Zero);
            keybd_event(HKey, 0, 0, UIntPtr.Zero);
            keybd_event(HKey, 0, KeyUp, UIntPtr.Zero);
            keybd_event(WindowsKey, 0, KeyUp, UIntPtr.Zero);
        }
    }
}
