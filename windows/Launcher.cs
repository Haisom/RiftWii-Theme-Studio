// SPDX-FileCopyrightText: 2026 RiftWii Theme Studio contributors
// SPDX-License-Identifier: GPL-3.0-or-later
// Small Windows launcher. Keep the editor and its private runtime together.
using System;
using System.Diagnostics;
using System.Drawing;
using System.IO;
using System.IO.Compression;
using System.Net;
using System.Reflection;
using System.Security.Cryptography;
using System.Threading.Tasks;
using System.Windows.Forms;

[assembly: AssemblyTitle("RiftWii Theme Studio")]
[assembly: AssemblyVersion("0.1.0.0")]

internal static class Launcher
{
    const string Title = "RiftWii Theme Studio";
    static readonly string Root = AppDomain.CurrentDomain.BaseDirectory;
    static readonly string Runtime = Path.Combine(Root, "runtime-0.1");
    static readonly string Python = Path.Combine(Runtime, "pythonw.exe");

    static void Download(string path, string[] part, Action<string> status)
    {
        var length = long.Parse(part[3]);
        using (var web = new WebClient())
        using (var input = web.OpenRead(part[1]))
        using (var output = new FileStream(path, FileMode.CreateNew, FileAccess.Write))
        {
            var buffer = new byte[65536];
            long next = 0;
            int count;
            while ((count = input.Read(buffer, 0, buffer.Length)) != 0)
            {
                if (output.Position + count > length)
                    throw new IOException("Unexpected download size for " + part[0] + ".");
                output.Write(buffer, 0, count);
                if (output.Position >= next)
                {
                    status("Downloading " + part[0] + "   " + output.Position * 100 / length + "%");
                    next = output.Position + 256 * 1024;
                }
            }
            if (output.Position != length) throw new IOException("Incomplete download of " + part[0] + ".");
        }
        using (var sha = SHA256.Create())
        using (var data = File.OpenRead(path))
        {
            string hash = BitConverter.ToString(sha.ComputeHash(data)).Replace("-", "");
            if (!String.Equals(hash, part[2], StringComparison.OrdinalIgnoreCase))
                throw new IOException("The download of " + part[0] + " failed verification.");
        }
    }

    static void Prepare(Action<string> status)
    {
        // Publish the environment only after every download and extraction succeeds.
        if (Directory.Exists(Runtime))
            throw new IOException("The runtime folder is incomplete. Extract the ZIP again in a new folder.");
        string stage = Path.Combine(Root, ".setup-" + Guid.NewGuid().ToString("N"));
        Directory.CreateDirectory(stage);
        try
        {
            ServicePointManager.SecurityProtocol = SecurityProtocolType.Tls12;
            using (var stream = Assembly.GetExecutingAssembly().GetManifestResourceStream("downloads"))
            using (var reader = new StreamReader(stream))
            {
                string line;
                while ((line = reader.ReadLine()) != null)
                {
                    string[] part = line.Split('|');
                    status("Connecting for " + part[0] + "...");
                    string zip = Path.Combine(stage, "download.zip");
                    Download(zip, part, status);
                    status("Preparing " + part[0] + "...");
                    ZipFile.ExtractToDirectory(zip, stage);
                    File.Delete(zip);
                }
            }
            File.WriteAllText(Path.Combine(stage, "python312._pth"), "python312.zip\r\n.\r\n..\r\n");
            Directory.Move(stage, Runtime);
        }
        finally
        {
            if (Directory.Exists(stage)) Directory.Delete(stage, true);
        }
    }

    static void SetupWindow()
    {
        using (var window = new Form())
        {
            window.Text = Title;
            window.StartPosition = FormStartPosition.CenterScreen;
            window.FormBorderStyle = FormBorderStyle.FixedDialog;
            window.ControlBox = false;
            window.ClientSize = new Size(460, 115);
            var label = new Label { AutoSize = true, Location = new Point(20, 22),
                                    Font = new Font("Segoe UI", 11), Text = "Getting ready..." };
            var bar = new ProgressBar { Location = new Point(22, 65), Size = new Size(415, 15),
                                       Style = ProgressBarStyle.Marquee };
            window.Controls.Add(label);
            window.Controls.Add(bar);
            Exception failure = null;
            window.Shown += async delegate {
                try
                {
                    var progress = new Progress<string>(message => label.Text = message);
                    await Task.Run(() => Prepare(((IProgress<string>)progress).Report));
                }
                catch (Exception e) { failure = e; }
                window.Close();
            };
            window.ShowDialog();
            if (failure != null) throw failure;
        }
    }

    [STAThread]
    static int Main(string[] args)
    {
        bool test = args.Length == 1 && args[0] == "--self-test";
        bool handoff = args.Length > 0 && (args[0] == "--agent-workspace" || args[0] == "--check-addon");
        if (handoff && args.Length != (args[0] == "--check-addon" ? 4 : 3)) return 2;
        bool headless = test || handoff;
        try
        {
            if (!File.Exists(Path.Combine(Root, "studio.py")) ||
                !File.Exists(Path.Combine(Root, "data", "riftpaint.dll")))
                throw new IOException("Extract the whole Windows ZIP before starting Studio.");
            if (!File.Exists(Python))
            {
                // Automation never triggers an unexpected interactive setup.
                if (handoff) return 2;
                if (test) Prepare(Console.WriteLine);
                else
                {
                    Application.EnableVisualStyles();
                    if (MessageBox.Show("Download 140 MB of components from Python.org and PyPI? " +
                        "They stay beside Studio in this folder. You can edit offline after setup.",
                        Title, MessageBoxButtons.OKCancel, MessageBoxIcon.Information) != DialogResult.OK) return 0;
                    SetupWindow();
                }
            }
            string path = Path.Combine(Root, "studio.py");
            string options = "\"" + path + "\"";
            if (test) options += " --self-test";
            else if (handoff)
            {
                options += " " + args[0];
                for (int i = 1; i < args.Length; ++i)
                {
                    string full = Path.GetFullPath(args[i]);
                    if (full.EndsWith("\\")) full += "\\";
                    options += " \"" + full + "\"";
                }
            }
            else if (args.Length == 1 && File.Exists(args[0]))
                options += " \"" + Path.GetFullPath(args[0]) + "\"";
            var start = new ProcessStartInfo(headless ? Path.Combine(Runtime, "python.exe") : Python, options) {
                WorkingDirectory = Root, UseShellExecute = false, CreateNoWindow = true
            };
            using (var editor = Process.Start(start))
            {
                editor.WaitForExit();
                if (editor.ExitCode != 0 && !headless)
                    throw new IOException("Studio exited with code " + editor.ExitCode +
                        ". See TESTING.md for troubleshooting.");
                return editor.ExitCode;
            }
        }
        catch (Exception e)
        {
            if (headless) Console.Error.WriteLine(e);
            else MessageBox.Show(e.Message + "\n\nCheck your connection and extract Studio to a short, writable path.",
                                 Title, MessageBoxButtons.OK, MessageBoxIcon.Error);
            return 1;
        }
    }
}
