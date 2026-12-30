using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;
using Microsoft.Web.WebView2.Core;
using Microsoft.Web.WebView2.WinForms;

class Studio : Form {
    Process service;
    [STAThread]
    static void Main() {
        Application.EnableVisualStyles();
        Application.Run(new Studio());
    }
    Studio() {
        Text = "R-cut · 接片 / 剪片";
        Width = 1120; Height = 820;
        Icon = System.Drawing.Icon.ExtractAssociatedIcon(Application.ExecutablePath);
        Shown += async (sender, args) => {
            try {
                string root = AppDomain.CurrentDomain.BaseDirectory;
                var start = new ProcessStartInfo(Path.Combine(root, "service", "studio-service.exe")) {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true
                };
                service = Process.Start(start);
                service.EnableRaisingEvents = true;
                service.Exited += (s,e) => {
                    if (IsHandleCreated && !Disposing) BeginInvoke((Action)(() => {
                        MessageBox.Show("视频服务已退出，请重新启动应用。"); Close();
                    }));
                };
                var url = new Uri(await service.StandardOutput.ReadLineAsync());
                if (url.Host != "127.0.0.1" || url.Scheme != "http") throw new IOException();
                var view = new WebView2 { Dock = DockStyle.Fill };
                Controls.Add(view);
                var profile = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "R-cut", "WebView2");
                var env = await CoreWebView2Environment.CreateAsync(null, profile);
                await view.EnsureCoreWebView2Async(env);
                view.CoreWebView2.NavigationStarting += (s,e) => {
                    if (!e.Uri.StartsWith(url.AbsoluteUri, StringComparison.Ordinal)) e.Cancel = true;
                };
                view.CoreWebView2.NewWindowRequested += (s,e) => e.Handled = true;
                view.Source = url;
            } catch (Exception ex) {
                MessageBox.Show("启动失败，请确认已安装 Microsoft Edge WebView2 Runtime。\n" + ex.Message);
                Close();
            }
        };
    }
    protected override void OnFormClosed(FormClosedEventArgs e) {
        if (service != null && !service.HasExited) {
            service.EnableRaisingEvents = false;
            using (var stop = Process.Start(new ProcessStartInfo(
                Path.Combine(Environment.SystemDirectory,"taskkill.exe"), "/PID "+service.Id+" /T /F")
                {UseShellExecute=false, CreateNoWindow=true})) stop.WaitForExit(5000);
        }
        base.OnFormClosed(e);
    }
}
