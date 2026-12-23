// XiaoEr.exe: the studio in its own window (Microsoft Edge WebView2). Starts the local server, shows it, and stops it on exit.
// Compiled by installer\build.ps1 with the C# compiler that is part of Windows, so C# 5 syntax only.
//   XiaoEr.exe          open the studio (a second start only brings the window to the front)
//   XiaoEr.exe --quit   ask the running app to stop and wait for it (used by updates and uninstall)
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.Net;
using System.Reflection;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Text.RegularExpressions;
using System.Threading;
using System.Threading.Tasks;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

[assembly: AssemblyTitle("XiaoEr AI Reel Studio")]
[assembly: AssemblyProduct("XiaoEr AI Reel Studio")]
[assembly: AssemblyCompany("NEKOFLY")]
[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.6.2", FrameworkDisplayName = ".NET Framework 4.6.2")]

static class Program
{
    public const string Title = "XiaoEr AI Reel Studio";
    public static readonly string Root = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');

    [DllImport("user32.dll")]
    static extern bool AllowSetForegroundWindow(int processId);

    [STAThread]
    static int Main(string[] args)
    {
        // names contain the install folder, so two copies in different folders do not disturb each other
        string id;
        using (var sha = SHA256.Create())
            id = "XiaoErStudio-" + BitConverter.ToString(sha.ComputeHash(Encoding.UTF8.GetBytes(Root.ToLowerInvariant())), 0, 8).Replace("-", "");
        bool quit = args.Length > 0 && args[0] == "--quit";
        using (var show = new EventWaitHandle(false, EventResetMode.AutoReset, id + "-show"))
        using (var stop = new EventWaitHandle(false, EventResetMode.AutoReset, id + "-quit"))
        using (var mutex = new Mutex(false, id))
        {
            if (!Own(mutex, 0))
            {
                if (quit)
                {
                    stop.Set();
                    if (!Own(mutex, 150000)) return 1;
                    mutex.ReleaseMutex();
                    return 0;
                }
                AllowSetForegroundWindow(-1);
                show.Set();
                return 0;
            }
            try
            {
                if (quit) return 0;
                stop.Reset();
                Application.EnableVisualStyles();
                Application.SetCompatibleTextRenderingDefault(false);
                Application.Run(new MainForm(show, stop));
                return 0;
            }
            finally { mutex.ReleaseMutex(); }
        }
    }

    static bool Own(Mutex m, int ms)
    {
        try { return m.WaitOne(ms); }
        catch (AbandonedMutexException) { return true; }
    }
}

class MainForm : Form
{
    readonly Label label = new Label();
    readonly NotifyIcon tray = new NotifyIcon();
    readonly string url, data = Path.Combine(Program.Root, "data");
    WebView2 web;
    bool starting = true, quitAsked, closing, done, inBrowser, asking;

    public MainForm(EventWaitHandle show, EventWaitHandle stop)
    {
        url = "http://localhost:" + Port();
        Text = Program.Title;
        Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        AutoScaleMode = AutoScaleMode.Dpi;
        BackColor = Color.FromArgb(18, 20, 26);
        StartPosition = FormStartPosition.CenterScreen;
        Rectangle area = Screen.PrimaryScreen.WorkingArea;
        Size = new Size(Math.Min(1440, area.Width * 92 / 100), Math.Min(920, area.Height * 92 / 100));
        MinimumSize = new Size(420, 480);

        label.Dock = DockStyle.Fill;
        label.TextAlign = ContentAlignment.MiddleCenter;
        label.ForeColor = Color.White;
        label.Font = new Font("Segoe UI", 12f);
        label.Text = "Starting XiaoEr... The first start can take a minute.\n\nកំពុងបើក XiaoEr... ការបើកលើកដំបូងអាចចំណាយពេលមួយនាទី។";
        Controls.Add(label);

        var menu = new ContextMenuStrip();
        menu.Items.Add("Open XiaoEr / បើក XiaoEr", null, delegate { Open(); });
        menu.Items.Add("Exit / ចេញ", null, delegate { AskToClose(); });
        tray.Icon = Icon;
        tray.Text = Program.Title;
        tray.ContextMenuStrip = menu;
        tray.DoubleClick += delegate { Open(); };
        tray.Visible = true;

        IntPtr force = Handle; // the events below need the window handle
        ThreadPool.RegisterWaitForSingleObject(show, delegate { Post(Open); }, null, -1, false);
        ThreadPool.RegisterWaitForSingleObject(stop, delegate { Post(delegate { Quit(); }); }, null, -1, false);
    }

    void Post(Action a)
    {
        try { BeginInvoke(a); }
        catch (InvalidOperationException) { } // the window is already gone
    }

    static string Port()
    {
        try
        {
            foreach (string line in File.ReadAllLines(Path.Combine(Program.Root, ".env")))
            {
                Match m = Regex.Match(line, "^\\s*STUDIO_PORT\\s*=\\s*[\"']?(\\d+)");
                if (m.Success) return m.Groups[1].Value;
            }
        }
        catch (IOException) { }
        return "8091"; // the same default as start.ps1
    }

    protected override async void OnShown(EventArgs e)
    {
        base.OnShown(e);
        string error = null;
        try { error = await Task.Run(() => Launch()); }
        catch (Exception x) { error = x.Message; }
        starting = false;
        if (quitAsked) { Quit(); return; }
        if (error != null)
        {
            MessageBox.Show(this, "XiaoEr could not start. / មិនអាចបើក XiaoEr បានទេ។\n\n" + error, Program.Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            Quit();
            return;
        }
        await ShowStudio();
    }

    // Output is not redirected: the server inherits the pipes and would keep them open for ever.
    static int Script(string name)
    {
        var p = new ProcessStartInfo(Path.Combine(Environment.SystemDirectory, "WindowsPowerShell\\v1.0\\powershell.exe"),
            "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" + Path.Combine(Program.Root, "scripts", name) + "\"");
        p.UseShellExecute = false;
        p.CreateNoWindow = true;
        p.WorkingDirectory = Program.Root;
        using (Process run = Process.Start(p)) { run.WaitForExit(); return run.ExitCode; }
    }

    string Launch()
    {
        string report = Path.Combine(data, "logs", "launch-error.txt");
        if (File.Exists(report)) File.Delete(report);
        if (Script("launch.ps1") == 0) return null;
        return File.Exists(report) ? File.ReadAllText(report) : "See " + Path.Combine(data, "logs");
    }

    async Task ShowStudio()
    {
        try
        {
            if (web != null) { Controls.Remove(web); web.Dispose(); }
            web = new WebView2();
            web.Dock = DockStyle.Fill;
            web.DefaultBackgroundColor = BackColor;
            Controls.Add(web);
            web.BringToFront();
            CoreWebView2Environment env = await CoreWebView2Environment.CreateAsync(null, Path.Combine(data, "webview"));
            await web.EnsureCoreWebView2Async(env);
            CoreWebView2 core = web.CoreWebView2;
            core.Settings.IsStatusBarEnabled = false;
            core.NewWindowRequested += (s, a) => { a.Handled = true; External(a.Uri); };
            core.NavigationStarting += (s, a) =>
            {
                if (Inside(a.Uri)) return;
                a.Cancel = true;
                if (a.IsUserInitiated) External(a.Uri);
            };
            core.ProcessFailed += (s, a) =>
            {
                if (closing) return;
                if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.RenderProcessExited) Post(delegate { core.Reload(); });
                else if (a.ProcessFailedKind == CoreWebView2ProcessFailedKind.BrowserProcessExited) Post(async delegate { await ShowStudio(); });
            };
            core.Navigate(url + "/");
        }
        catch (Exception x)
        {
            if (closing || IsDisposed) return;
            // no WebView2 on this PC (possible on Windows 10): the studio itself runs, so use the browser
            inBrowser = true;
            if (web != null) { Controls.Remove(web); web.Dispose(); web = null; }
            label.Text = "XiaoEr is open in your browser: " + url + "\nXiaoEr បើកនៅក្នុងកម្មវិធីរុករករបស់អ្នក។";
            MessageBox.Show(this, "The app window needs Microsoft Edge WebView2, so XiaoEr opens in your browser instead.\n" +
                "បង្អួចកម្មវិធីត្រូវការ Microsoft Edge WebView2 ដូច្នេះ XiaoEr នឹងបើកនៅក្នុងកម្មវិធីរុករក។\n\n" +
                "https://developer.microsoft.com/microsoft-edge/webview2/\n\n" + x.Message, Program.Title, MessageBoxButtons.OK, MessageBoxIcon.Information);
            External(url);
        }
    }

    bool Inside(string address)
    {
        Uri u;
        if (!Uri.TryCreate(address, UriKind.Absolute, out u)) return false;
        if (u.Scheme == "about") return true;
        if (u.Scheme == "blob") return address.StartsWith("blob:" + url + "/", StringComparison.OrdinalIgnoreCase);
        return address.StartsWith(url + "/", StringComparison.OrdinalIgnoreCase);
    }

    static void External(string address)
    {
        Uri u;
        // web pages only: a page must not be able to start other programs
        if (!Uri.TryCreate(address, UriKind.Absolute, out u) || (u.Scheme != "http" && u.Scheme != "https")) return;
        try { Process.Start(new ProcessStartInfo(u.AbsoluteUri) { UseShellExecute = true }); }
        catch (System.ComponentModel.Win32Exception) { }
    }

    void Open()
    {
        if (closing) return;
        Show();
        if (WindowState == FormWindowState.Minimized) WindowState = FormWindowState.Normal;
        Activate();
        if (inBrowser) External(url);
    }

    bool Rendering()
    {
        try
        {
            var r = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:" + new Uri(url).Port + "/api/health");
            r.Timeout = 5000;
            r.Proxy = null;
            using (WebResponse a = r.GetResponse())
            using (var s = new StreamReader(a.GetResponseStream()))
                return Regex.IsMatch(s.ReadToEnd(), "\"(running|queued)\"\\s*:\\s*[1-9]");
        }
        catch (WebException) { return false; }
    }

    bool TelegramRuns()
    {
        try
        {
            int pid = int.Parse(File.ReadAllText(Path.Combine(data, "telegram.pid")).Trim('\uFEFF', ' ', '\r', '\n'));
            using (Process p = Process.GetProcessById(pid))
                return p.MainModule.FileName.StartsWith(Program.Root + "\\", StringComparison.OrdinalIgnoreCase);
        }
        catch (Exception) { return false; } // no file, or that process has ended
    }

    protected override void OnFormClosing(FormClosingEventArgs e)
    {
        base.OnFormClosing(e);
        if (done || e.CloseReason == CloseReason.WindowsShutDown) { tray.Visible = false; return; }
        e.Cancel = true;
        AskToClose();
    }

    async void AskToClose()
    {
        if (closing || asking) return;
        if (starting) { Quit(); return; }
        asking = true;
        try
        {
            bool rendering = await Task.Run(() => Rendering()), telegram = TelegramRuns();
            if (closing) return;
            if (rendering || telegram)
            {
                DialogResult r = Ask(rendering, telegram);
                if (closing || r == DialogResult.Cancel) return;
                if (r == DialogResult.Yes)
                {
                    Hide();
                    tray.ShowBalloonTip(5000, Program.Title, "Still running here. / កំពុងដំណើរការនៅទីនេះ។", ToolTipIcon.Info);
                    return;
                }
            }
        }
        finally { asking = false; }
        Quit();
    }

    DialogResult Ask(bool rendering, bool telegram)
    {
        using (var f = new Form())
        {
            f.Text = Program.Title;
            f.Icon = Icon;
            f.Font = new Font("Segoe UI", 10f);
            f.FormBorderStyle = FormBorderStyle.FixedDialog;
            f.MaximizeBox = f.MinimizeBox = false;
            f.AutoSize = true;
            f.AutoSizeMode = AutoSizeMode.GrowAndShrink;
            f.StartPosition = Visible ? FormStartPosition.CenterParent : FormStartPosition.CenterScreen;
            var box = new FlowLayoutPanel { FlowDirection = FlowDirection.TopDown, AutoSize = true, WrapContents = false, Padding = new Padding(16) };
            string text = "";
            if (rendering) text += "A video or another job is not finished. Stopping will interrupt it.\nវីដេអូ ឬការងារមួយមិនទាន់ចប់ទេ។ ការបញ្ឈប់នឹងកាត់ផ្ដាច់វា។\n\n";
            if (telegram) text += "The Telegram bot is running. It stops when XiaoEr stops.\nTelegram bot កំពុងដំណើរការ។ វានឹងឈប់ពេល XiaoEr ឈប់។\n\n";
            box.Controls.Add(new Label { AutoSize = true, Text = text.TrimEnd(), Margin = new Padding(3, 3, 3, 14) });
            Button keep = Choice("Keep running in the background / បន្តដំណើរការ", DialogResult.Yes);
            Button cancel = Choice("Cancel / បោះបង់", DialogResult.Cancel);
            box.Controls.Add(keep);
            box.Controls.Add(Choice("Stop and exit / បញ្ឈប់ ហើយចេញ", DialogResult.No));
            box.Controls.Add(cancel);
            f.Controls.Add(box);
            f.AcceptButton = keep;
            f.CancelButton = cancel;
            return Visible ? f.ShowDialog(this) : f.ShowDialog();
        }
    }

    static Button Choice(string text, DialogResult result)
    {
        return new Button { Text = text, DialogResult = result, AutoSize = true, MinimumSize = new Size(380, 38), Margin = new Padding(3, 3, 3, 6) };
    }

    async void Quit()
    {
        if (closing) return;
        label.Text = "Closing XiaoEr...\n\nកំពុងបិទ XiaoEr...";
        if (starting) { quitAsked = true; return; } // OnShown calls this again when the start script has ended
        closing = true;
        if (web != null) { Controls.Remove(web); web.Dispose(); web = null; }
        try { await Task.Run(() => Script("stop.ps1")); }
        catch (Exception) { }
        done = true;
        tray.Visible = false;
        Application.Exit();
    }
}
