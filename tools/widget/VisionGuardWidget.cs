// VisionGuard widget - a small Windows 11 card on the desktop, top right.
//
// The Windows counterpart of the Jetson's control app (tools/vg-control.sh):
// whether the engine is running and since when, Start / Restart / Stop, the
// machine's processor, memory and graphics load, and a switch that starts the
// engine when you sign in.
//
// Built by tools/install-widget.ps1 with the C# compiler that ships with
// Windows (.NET Framework 4.x, C# 5) - nothing to install. No XAML: the whole
// window is made in code so one csc call builds it.
//
// Rules it keeps (AGENTS.md):
//   - "Running" is said only when http://127.0.0.1:8000/healthz answers.
//   - Every action is written to its own log BEFORE it runs.
//   - Nothing is shown that was not measured, and the numbers come from the
//     same Windows counters as Task Manager (see Probe), so the two agree.

using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Net;
using System.Runtime.InteropServices;
using System.Text;
using System.Threading;
using System.Threading.Tasks;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Controls.Primitives;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;
using System.Windows.Shell;
using System.Windows.Threading;
using Microsoft.Win32;

namespace VisionGuard.Widget
{
    static class Program
    {
        [STAThread]
        static int Main(string[] args)
        {
            string root = null;
            bool signIn = false;
            for (int i = 0; i < args.Length; i++)
            {
                if (args[i] == "--root" && i + 1 < args.Length) root = args[++i];
                else if (args[i] == "--signin") signIn = true;
            }
            if (root == null || !File.Exists(System.IO.Path.Combine(root, "launch.ps1")))
            {
                MessageBox.Show("VisionGuard widget: the VisionGuard folder was not given or has no launch.ps1.\n" +
                                "Run tools\\install-widget.ps1 again.", "VisionGuard", MessageBoxButton.OK,
                                MessageBoxImage.Error);
                return 2;
            }

            bool first;
            using (var mutex = new Mutex(true, "Local\\VisionGuardWidget", out first))
            {
                if (!first) return 0;  // one card is enough; the running one stays
                var app = new Application();
                // So every `await` comes back to the window's thread, even before Run() starts.
                SynchronizationContext.SetSynchronizationContext(new DispatcherSynchronizationContext());
                app.ShutdownMode = ShutdownMode.OnMainWindowClose;
                var w = new WidgetWindow(root, signIn);
                return app.Run(w);
            }
        }
    }

    // ------------------------------------------------------------------ theme

    sealed class Theme
    {
        public bool Dark;
        public Color Text, Secondary, Tertiary, Fill, FillHover, FillPress, Stroke, Divider;
        public Color Accent, AccentHover, OnAccent, Track;
        public Color Success, Caution, Critical, Neutral, Solid;

        public static Theme Read()
        {
            var t = new Theme();
            t.Dark = ReadDword(@"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize", "AppsUseLightTheme", 1) == 0;
            if (t.Dark)
            {
                t.Text = C(0xFF, 0xFF, 0xFF, 0xFF);
                t.Secondary = C(0xC5, 0xFF, 0xFF, 0xFF);
                t.Tertiary = C(0x87, 0xFF, 0xFF, 0xFF);
                t.Fill = C(0x0F, 0xFF, 0xFF, 0xFF);
                t.FillHover = C(0x15, 0xFF, 0xFF, 0xFF);
                t.FillPress = C(0x08, 0xFF, 0xFF, 0xFF);
                t.Stroke = C(0x12, 0xFF, 0xFF, 0xFF);
                t.Divider = C(0x15, 0xFF, 0xFF, 0xFF);
                t.Track = C(0x28, 0xFF, 0xFF, 0xFF);
                t.OnAccent = C(0xFF, 0x00, 0x00, 0x00);
                t.Success = C(0xFF, 0x6C, 0xCB, 0x5F);
                t.Caution = C(0xFF, 0xFC, 0xE1, 0x00);
                t.Critical = C(0xFF, 0xFF, 0x99, 0xA4);
                t.Neutral = C(0xFF, 0x9D, 0x9D, 0x9D);
                t.Solid = C(0xFF, 0x2C, 0x2C, 0x2C);
            }
            else
            {
                t.Text = C(0xE4, 0x00, 0x00, 0x00);
                t.Secondary = C(0x9E, 0x00, 0x00, 0x00);
                t.Tertiary = C(0x72, 0x00, 0x00, 0x00);
                t.Fill = C(0xB3, 0xFF, 0xFF, 0xFF);
                t.FillHover = C(0x80, 0xF9, 0xF9, 0xF9);
                t.FillPress = C(0x4D, 0xF9, 0xF9, 0xF9);
                t.Stroke = C(0x18, 0x00, 0x00, 0x00);
                t.Divider = C(0x14, 0x00, 0x00, 0x00);
                t.Track = C(0x24, 0x00, 0x00, 0x00);
                t.OnAccent = C(0xFF, 0xFF, 0xFF, 0xFF);
                t.Success = C(0xFF, 0x0F, 0x7B, 0x0F);
                t.Caution = C(0xFF, 0x9D, 0x5D, 0x00);
                t.Critical = C(0xFF, 0xC4, 0x2B, 0x1C);
                t.Neutral = C(0xFF, 0x8A, 0x8A, 0x8A);
                t.Solid = C(0xFF, 0xF3, 0xF3, 0xF3);
            }

            // The accent the rest of Windows uses: Light 2 on dark, Dark 1 on light.
            Color light2 = C(0xFF, 0x60, 0xCD, 0xFF), dark1 = C(0xFF, 0x00, 0x5F, 0xB8);
            try
            {
                using (var k = Registry.CurrentUser.OpenSubKey(@"Software\Microsoft\Windows\CurrentVersion\Explorer\Accent"))
                {
                    var p = k == null ? null : k.GetValue("AccentPalette") as byte[];
                    if (p != null && p.Length >= 32)
                    {
                        light2 = C(0xFF, p[4], p[5], p[6]);
                        dark1 = C(0xFF, p[16], p[17], p[18]);
                    }
                }
            }
            catch { }
            t.Accent = t.Dark ? light2 : dark1;
            t.AccentHover = Color.FromArgb(0xE6, t.Accent.R, t.Accent.G, t.Accent.B);
            return t;
        }

        static int ReadDword(string key, string name, int fallback)
        {
            try
            {
                using (var k = Registry.CurrentUser.OpenSubKey(key))
                {
                    object v = k == null ? null : k.GetValue(name);
                    return v is int ? (int)v : fallback;
                }
            }
            catch { return fallback; }
        }

        static Color C(byte a, byte r, byte g, byte b) { return Color.FromArgb(a, r, g, b); }
    }

    // -------------------------------------------------------------- the card

    enum EngineState { Unknown, Stopped, Starting, Running, NotAnswering, Stopping, Failed }

    sealed class Sample
    {
        public bool Answers;
        public DateTime? Since;
        public double? Cpu;
        public double MemUsedGb, MemTotalGb;
        public double? GpuPct, GpuUsedGb, GpuTotalGb;
        public string GpuMissing;
        public bool EngineProcess;      // an engine Python process is alive (only looked for when /healthz is silent)
        public DateTime? ProcessStart;
    }

    // Right-click: Open console, Open log, Close widget.
    // Small and see-through: one status line with two round buttons, three rings
    // for this machine's load, and the sign-in switch. Numbers in full sit in the
    // tooltips, so the card itself stays quiet.
    sealed class WidgetWindow : Window
    {
        const string ConsoleUrl = "http://localhost:5173/";
        const string SettingsKey = @"Software\VisionGuard\Widget";

        readonly string root;
        readonly string actionLog;
        readonly string engineLog;

        Theme th;
        EngineState state = EngineState.Unknown;
        Process launcher;               // the hidden launch.ps1 this card started
        DateTime actionStarted;
        DateTime startSeen;             // when the current start was first seen, by anyone
        DateTime? stoppedAt;            // when the widget saw it stop
        bool launchAnswered;            // our own launch reached Running at least once
        string pendingConfirm;          // "stop" | "restart" while asking
        string lastProblem;             // one plain sentence, shown under the status
        bool acting;
        bool probing;
        Sample last;

        // ui
        Border surface;
        TextBlock statusText, sinceText, problemText, confirmText, autoLabel;
        Ellipse dot;
        Border powerBtn, restartBtn, confirmGo, confirmCancel;
        Grid confirmRow;
        Ring cpuR, memR, gpuR;
        Toggle autoToggle;
        Border divider;
        DispatcherTimer timer;
        Storyboard breathe;
        bool glass;
        bool compact;                   // the minimised view: one line
        Border sizeBtn;
        StackPanel rest;

        public WidgetWindow(string root, bool signIn)
        {
            this.root = root;
            string stateDir = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "VisionGuard");
            Directory.CreateDirectory(stateDir);
            actionLog = System.IO.Path.Combine(stateDir, "widget.log");
            engineLog = System.IO.Path.Combine(stateDir, "engine-widget.log");

            Title = "VisionGuard";
            Width = 264;
            SizeToContent = SizeToContent.Height;
            WindowStyle = WindowStyle.None;
            ResizeMode = ResizeMode.NoResize;
            ShowInTaskbar = false;
            Topmost = false;
            Background = Brushes.Transparent;
            UseLayoutRounding = true;
            WindowChrome.SetWindowChrome(this, new WindowChrome
            {
                CaptionHeight = 0,
                GlassFrameThickness = new Thickness(-1),
                ResizeBorderThickness = new Thickness(0),
                CornerRadius = new CornerRadius(0),
                UseAeroCaptionButtons = false,
            });

            th = Theme.Read();
            Content = Build();
            SetCompact(ReadSetting("Compact", 0) == 1);
            SourceInitialized += delegate { ApplyBackdrop(); ApplyTheme(); };
            Loaded += delegate { PlaceTopRight(); };
            // After a click it sinks back to the desktop, under your windows.
            Deactivated += delegate { SendToBack(); };
            SystemEvents.UserPreferenceChanged += OnPreferenceChanged;
            Closed += delegate { SystemEvents.UserPreferenceChanged -= OnPreferenceChanged; };

            timer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(2) };
            timer.Tick += delegate { Poll(); };
            timer.Start();
            Poll();

            if (signIn && ReadSetting("StartEngineAtSignIn", 0) == 1)
                StartAfterFirstProbe();
        }

        // ------------------------------------------------------------- build

        UIElement Build()
        {
            var stack = new StackPanel { Margin = new Thickness(14, 12, 12, 12) };

            // status line: dot, word, since; two round buttons on the right
            var top = new Grid { Background = Brushes.Transparent };
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            top.ColumnDefinitions.Add(new ColumnDefinition());
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            dot = new Ellipse { Width = 8, Height = 8, Margin = new Thickness(0, 1, 9, 0), VerticalAlignment = VerticalAlignment.Center };
            var words = new StackPanel { VerticalAlignment = VerticalAlignment.Center };
            statusText = Txt("Checking…", 15, FontWeights.SemiBold);
            statusText.FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI");
            sinceText = Txt(" ", 11, FontWeights.Normal);
            words.Children.Add(statusText); words.Children.Add(sinceText);
            words.Cursor = Cursors.Hand;
            words.ToolTip = "Open the console";
            words.MouseLeftButtonUp += delegate { OpenUrl(ConsoleUrl); };
            restartBtn = Round("", "Restart the engine", delegate { Ask("restart"); });
            restartBtn.Margin = new Thickness(0, 0, 6, 0);
            powerBtn = Round("", "Start the engine", delegate
            {
                if (IsUp()) Ask("stop"); else DoStart();
            });
            // minimise / expand: a quiet chevron, no fill until the pointer is on it
            var chevron = new TextBlock { FontFamily = IconFont(), FontSize = 10, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            sizeBtn = new Border { Width = 22, Height = 30, CornerRadius = new CornerRadius(4), Child = chevron, Margin = new Thickness(4, 0, -4, 0) };
            Wire(sizeBtn, delegate { SetCompact(!compact); });
            sizeBtn.Tag = "ghost";
            Grid.SetColumn(words, 1); Grid.SetColumn(restartBtn, 2); Grid.SetColumn(powerBtn, 3); Grid.SetColumn(sizeBtn, 4);
            top.Children.Add(dot); top.Children.Add(words); top.Children.Add(restartBtn); top.Children.Add(powerBtn); top.Children.Add(sizeBtn);
            top.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e)
            {
                if (e.ClickCount > 1) return;
                try { DragMove(); } catch { }
                WriteSetting("Left", (int)Left); WriteSetting("Top", (int)Top);
            };
            stack.Children.Add(top);

            problemText = Txt("", 11, FontWeights.Normal);
            problemText.Margin = new Thickness(17, 6, 0, 0);
            problemText.TextWrapping = TextWrapping.Wrap;
            problemText.Visibility = Visibility.Collapsed;
            problemText.Cursor = Cursors.Hand;
            problemText.ToolTip = "Open the log";
            problemText.MouseLeftButtonUp += delegate { OpenLog(); };
            stack.Children.Add(problemText);

            // everything below hides in the minimised view
            rest = new StackPanel();
            stack.Children.Add(rest);

            // the question that guards Stop and Restart
            confirmRow = new Grid { Visibility = Visibility.Collapsed, Margin = new Thickness(0, 10, 0, 0) };
            confirmRow.ColumnDefinitions.Add(new ColumnDefinition());
            confirmRow.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            confirmRow.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            confirmText = Txt("", 12, FontWeights.Normal);
            confirmText.VerticalAlignment = VerticalAlignment.Center;
            confirmText.TextWrapping = TextWrapping.Wrap;
            confirmGo = Pill("Stop", delegate { Confirmed(); });
            confirmGo.Margin = new Thickness(8, 0, 6, 0);
            confirmCancel = Pill("Cancel", delegate { pendingConfirm = null; Render(); });
            Grid.SetColumn(confirmGo, 1); Grid.SetColumn(confirmCancel, 2);
            confirmRow.Children.Add(confirmText); confirmRow.Children.Add(confirmGo); confirmRow.Children.Add(confirmCancel);
            rest.Children.Add(confirmRow);

            // three rings
            var rings = new UniformGrid { Columns = 3, Margin = new Thickness(0, 14, 0, 0) };
            cpuR = new Ring(this, "CPU");
            memR = new Ring(this, "Memory");
            gpuR = new Ring(this, "GPU");
            rings.Children.Add(cpuR.Root); rings.Children.Add(memR.Root); rings.Children.Add(gpuR.Root);
            rest.Children.Add(rings);

            divider = new Border { Height = 1, Margin = new Thickness(0, 12, 0, 10) };
            rest.Children.Add(divider);

            var auto = new Grid();
            auto.ColumnDefinitions.Add(new ColumnDefinition());
            auto.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            autoLabel = Txt("Start with Windows", 12, FontWeights.Normal);
            autoLabel.VerticalAlignment = VerticalAlignment.Center;
            autoLabel.ToolTip = "Starts the engine when you sign in to Windows";
            autoToggle = new Toggle(this, ReadSetting("StartEngineAtSignIn", 0) == 1);
            autoToggle.Changed += delegate(bool on)
            {
                WriteSetting("StartEngineAtSignIn", on ? 1 : 0);
                LogAction(on ? "start with Windows on" : "start with Windows off");
            };
            Grid.SetColumn(autoToggle.Root, 1);
            auto.Children.Add(autoLabel); auto.Children.Add(autoToggle.Root);
            rest.Children.Add(auto);

            surface = new Border { Child = stack, CornerRadius = new CornerRadius(8) };

            var menu = new ContextMenu();
            menu.Items.Add(MenuItem("Open console", delegate { OpenUrl(ConsoleUrl); }));
            menu.Items.Add(MenuItem("Open log", delegate { OpenLog(); }));
            menu.Items.Add(new Separator());
            menu.Items.Add(MenuItem("Close widget", delegate { Close(); }));
            surface.ContextMenu = menu;
            return surface;
        }

        static MenuItem MenuItem(string text, Action click)
        {
            var m = new MenuItem { Header = text };
            m.Click += delegate { click(); };
            return m;
        }

        TextBlock Txt(string text, double size, FontWeight weight)
        {
            return new TextBlock
            {
                Text = text, FontSize = size, FontWeight = weight,
                FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"),
            };
        }

        static FontFamily IconFont() { return new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets"); }

        // A round icon button, 30 px.
        Border Round(string glyph, string tip, Action click)
        {
            var g = new TextBlock { Text = glyph, FontFamily = IconFont(), FontSize = 12, HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center };
            var b = new Border { Width = 30, Height = 30, CornerRadius = new CornerRadius(15), BorderThickness = new Thickness(1), Child = g, ToolTip = tip };
            Wire(b, click);
            return b;
        }

        // A small text button for the confirm line.
        Border Pill(string text, Action click)
        {
            var t = Txt(text, 12, FontWeights.SemiBold);
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.VerticalAlignment = VerticalAlignment.Center;
            var b = new Border { Height = 26, Padding = new Thickness(12, 0, 12, 0), CornerRadius = new CornerRadius(13), BorderThickness = new Thickness(1), Child = t };
            Wire(b, click);
            return b;
        }

        void Wire(Border b, Action click)
        {
            if (b.Tag == null) b.Tag = false;
            b.Cursor = Cursors.Hand;
            b.Focusable = true;
            b.MouseEnter += delegate { Paint(b, "hover"); };
            b.MouseLeave += delegate { Paint(b, "rest"); };
            b.MouseLeftButtonDown += delegate(object s, MouseButtonEventArgs e) { Paint(b, "press"); e.Handled = true; };
            b.MouseLeftButtonUp += delegate(object s, MouseButtonEventArgs e)
            {
                Paint(b, b.IsMouseOver ? "hover" : "rest");
                if (b.IsEnabled && b.IsMouseOver) click();
                e.Handled = true;
            };
            b.KeyDown += delegate(object s, KeyEventArgs e)
            {
                if (e.Key == Key.Enter || e.Key == Key.Space) { click(); e.Handled = true; }
            };
            b.IsEnabledChanged += delegate { b.Opacity = b.IsEnabled ? 1 : 0.35; };
        }

        void SetPrimary(Border b, bool primary) { b.Tag = primary; Paint(b, b.IsMouseOver ? "hover" : "rest"); }

        void Paint(Border b, string how)
        {
            bool primary = b.Tag is bool && (bool)b.Tag;
            var label = (TextBlock)b.Child;
            if (b.Tag is string)
            {
                b.Background = how == "rest" ? Brushes.Transparent : new SolidColorBrush(how == "hover" ? th.FillHover : th.FillPress);
                b.BorderBrush = Brushes.Transparent;
                label.Foreground = new SolidColorBrush(th.Secondary);
                return;
            }
            if (primary)
            {
                byte a = how == "hover" ? (byte)0xE6 : how == "press" ? (byte)0xCC : (byte)0xFF;
                b.Background = new SolidColorBrush(Color.FromArgb(a, th.Accent.R, th.Accent.G, th.Accent.B));
                b.BorderBrush = Brushes.Transparent;
                label.Foreground = new SolidColorBrush(th.OnAccent);
            }
            else
            {
                b.Background = new SolidColorBrush(how == "hover" ? th.FillHover : how == "press" ? th.FillPress : th.Fill);
                b.BorderBrush = new SolidColorBrush(th.Stroke);
                label.Foreground = new SolidColorBrush(th.Text);
            }
        }

        // ------------------------------------------------------------- theme

        void ApplyTheme()
        {
            statusText.Foreground = new SolidColorBrush(th.Text);
            sinceText.Foreground = new SolidColorBrush(th.Secondary);
            confirmText.Foreground = new SolidColorBrush(th.Text);
            autoLabel.Foreground = new SolidColorBrush(th.Secondary);
            divider.Background = new SolidColorBrush(th.Divider);
            surface.Background = glass ? Brushes.Transparent : new SolidColorBrush(th.Solid);
            foreach (var b in new[] { powerBtn, restartBtn, confirmGo, confirmCancel, sizeBtn }) Paint(b, "rest");
            foreach (var r in new[] { cpuR, memR, gpuR }) r.Repaint();
            autoToggle.Repaint();
            Render();
        }

        void OnPreferenceChanged(object s, UserPreferenceChangedEventArgs e)
        {
            if (e.Category != UserPreferenceCategory.General && e.Category != UserPreferenceCategory.VisualStyle &&
                e.Category != UserPreferenceCategory.Color) return;
            Dispatcher.BeginInvoke(new Action(delegate
            {
                th = Theme.Read();
                ApplyBackdrop();
                ApplyTheme();
            }));
        }

        public Theme T { get { return th; } }

        // ----------------------------------------------------- window chrome

        [DllImport("dwmapi.dll")]
        static extern int DwmSetWindowAttribute(IntPtr hwnd, int attr, ref int value, int size);
        [DllImport("user32.dll")]
        static extern int GetWindowLong(IntPtr hwnd, int index);
        [DllImport("user32.dll")]
        static extern int SetWindowLong(IntPtr hwnd, int index, int value);
        [DllImport("user32.dll", EntryPoint = "SetWindowLongPtrW")]
        static extern IntPtr SetOwner64(IntPtr hwnd, int index, IntPtr value);
        [DllImport("user32.dll", EntryPoint = "SetWindowLongW")]
        static extern IntPtr SetOwner32(IntPtr hwnd, int index, IntPtr value);
        [DllImport("user32.dll", CharSet = CharSet.Unicode)]
        static extern IntPtr FindWindow(string cls, string title);
        [DllImport("user32.dll")]
        static extern bool SetWindowPos(IntPtr hwnd, IntPtr after, int x, int y, int cx, int cy, uint flags);
        [DllImport("user32.dll")]
        static extern int SetWindowCompositionAttribute(IntPtr hwnd, ref CompositionData data);

        [StructLayout(LayoutKind.Sequential)]
        struct AccentPolicy { public int State; public int Flags; public uint Tint; public int Animation; }
        [StructLayout(LayoutKind.Sequential)]
        struct CompositionData { public int Attribute; public IntPtr Data; public int Size; }

        void ApplyBackdrop()
        {
            var hwnd = new WindowInteropHelper(this).Handle;
            if (hwnd == IntPtr.Zero) return;
            // Kept out of Alt+Tab, like the rest of the desktop.
            const int GWL_EXSTYLE = -20, WS_EX_TOOLWINDOW = 0x80;
            SetWindowLong(hwnd, GWL_EXSTYLE, GetWindowLong(hwnd, GWL_EXSTYLE) | WS_EX_TOOLWINDOW);
            PinToDesktop(hwnd);

            int dark = th.Dark ? 1 : 0, round = 2 /* DWMWCP_ROUND */;
            DwmSetWindowAttribute(hwnd, 20, ref dark, 4);     // DWMWA_USE_IMMERSIVE_DARK_MODE
            DwmSetWindowAttribute(hwnd, 33, ref round, 4);    // DWMWA_WINDOW_CORNER_PREFERENCE

            // Frosted glass, lighter than Windows' own panels: the desktop shows through.
            // Tint is ABGR; about 45 % of the theme's surface colour.
            uint tint = th.Dark ? 0x73202020u : 0x73F3F3F3u;
            var accent = new AccentPolicy { State = 4 /* ACRYLICBLURBEHIND */, Flags = 0, Tint = tint };
            int size = Marshal.SizeOf(accent);
            IntPtr p = Marshal.AllocHGlobal(size);
            int ok;
            try
            {
                Marshal.StructureToPtr(accent, p, false);
                var data = new CompositionData { Attribute = 19 /* WCA_ACCENT_POLICY */, Data = p, Size = size };
                ok = SetWindowCompositionAttribute(hwnd, ref data);
            }
            finally { Marshal.FreeHGlobal(p); }

            var src = HwndSource.FromHwnd(hwnd);
            glass = ok != 0;
            if (glass && src != null && src.CompositionTarget != null) src.CompositionTarget.BackgroundColor = Colors.Transparent;
        }

        // A desktop widget: owned by the desktop window (Progman), so "Show desktop" and
        // Win+D leave it where it is, and it lives under every normal window.
        void PinToDesktop(IntPtr hwnd)
        {
            IntPtr desktop = FindWindow("Progman", null);
            if (desktop == IntPtr.Zero) return;
            const int GWLP_HWNDPARENT = -8;
            if (IntPtr.Size == 8) SetOwner64(hwnd, GWLP_HWNDPARENT, desktop);
            else SetOwner32(hwnd, GWLP_HWNDPARENT, desktop);
            SendToBack();
        }

        void SendToBack()
        {
            var hwnd = new WindowInteropHelper(this).Handle;
            if (hwnd == IntPtr.Zero) return;
            const uint NOSIZE = 0x1, NOMOVE = 0x2, NOACTIVATE = 0x10;
            SetWindowPos(hwnd, new IntPtr(1) /* HWND_BOTTOM */, 0, 0, 0, 0, NOSIZE | NOMOVE | NOACTIVATE);
        }

        void PlaceTopRight()
        {
            var area = SystemParameters.WorkArea;
            int left = ReadSetting("Left", int.MinValue), top = ReadSetting("Top", int.MinValue);
            bool saved = left != int.MinValue && top != int.MinValue &&
                         left >= SystemParameters.VirtualScreenLeft && left + 40 <= SystemParameters.VirtualScreenLeft + SystemParameters.VirtualScreenWidth &&
                         top >= SystemParameters.VirtualScreenTop && top + 40 <= SystemParameters.VirtualScreenTop + SystemParameters.VirtualScreenHeight;
            Left = saved ? left : area.Right - ActualWidth - 16;
            Top = saved ? top : area.Top + 16;
        }

        // ------------------------------------------------------------ polling

        async void Poll()
        {
            if (probing) return;
            probing = true;
            Sample s;
            try { s = await Task.Run(new Func<Sample>(Probe.Take)); }
            finally { probing = false; }
            last = s;
            Advance(s);
            Render();
        }

        // The state is read fresh every 2 seconds from two facts: does /healthz answer,
        // and is an engine process alive. Who started it - this card, the desktop icon,
        // a terminal - makes no difference to what is shown.
        void Advance(Sample s)
        {
            if (state == EngineState.Stopping) return; // the stop task decides
            EngineState was = state;
            bool ours = launcher != null && !HasExited(launcher);

            if (s.Answers)
            {
                if (was == EngineState.Unknown) LogAction("widget opened: engine already running");
                else if (was != EngineState.Running)
                    LogAction(was == EngineState.NotAnswering ? "engine answers again" : "engine answered");
                state = EngineState.Running;
                lastProblem = null;
                if (launcher != null) launchAnswered = true;
            }
            else if (s.EngineProcess)
            {
                if (was == EngineState.Running || was == EngineState.NotAnswering)
                {
                    if (was == EngineState.Running) LogAction("engine stopped answering but is still running");
                    state = EngineState.NotAnswering;
                }
                else
                {
                    if (was != EngineState.Starting)
                    {
                        startSeen = s.ProcessStart ?? DateTime.Now;
                        if (launcher == null) LogAction("engine starting (started outside the widget)");
                    }
                    state = EngineState.Starting;
                }
            }
            else if (ours && !launchAnswered)
            {
                // our launcher is still getting ready to start Python
                if (was != EngineState.Starting) startSeen = DateTime.Now;
                state = EngineState.Starting;
            }
            else if (launcher != null && !launchAnswered)
            {
                state = EngineState.Failed;
                lastProblem = "It did not start. Click to see why.";
                LogAction("start failed: the launcher exited, exit code " + SafeExit(launcher));
                launcher = null;
            }
            else
            {
                if (was == EngineState.Running || was == EngineState.NotAnswering || was == EngineState.Starting)
                {
                    stoppedAt = DateTime.Now;
                    LogAction("engine stopped (seen by the widget)");
                }
                if (was != EngineState.Failed) state = EngineState.Stopped;
                launcher = null;
            }
        }

        bool IsUp()
        {
            return state == EngineState.Running || state == EngineState.NotAnswering || state == EngineState.Starting;
        }

        // ------------------------------------------------------------- render

        void Render()
        {
            if (statusText == null) return;
            Color c; string head;
            switch (state)
            {
                case EngineState.Running: c = th.Success; head = "Running"; break;
                case EngineState.Starting: c = th.Caution; head = "Starting…"; break;
                case EngineState.Stopping: c = th.Caution; head = "Stopping…"; break;
                case EngineState.NotAnswering: c = th.Critical; head = "Not answering"; break;
                case EngineState.Failed: c = th.Critical; head = "Not running"; break;
                case EngineState.Stopped: c = th.Neutral; head = "Stopped"; break;
                default: c = th.Neutral; head = "Checking…"; break;
            }
            statusText.Text = head;
            dot.Fill = new SolidColorBrush(c);
            Breathe(state == EngineState.Starting || state == EngineState.Stopping);

            string since = "VisionGuard engine";
            if (state == EngineState.Running && last != null && last.Since.HasValue)
                since = "Since " + When(last.Since.Value);
            else if (state == EngineState.Starting)
            {
                double min = (DateTime.Now - startSeen).TotalMinutes;
                since = min < 2.5 ? "Loading cameras, since " + When(startSeen)
                                  : "Still loading after " + Math.Floor(min) + " minutes";
            }
            else if (state == EngineState.NotAnswering)
                since = "Its process runs but it does not reply";
            else if (state == EngineState.Stopped && stoppedAt.HasValue)
                since = "Stopped at " + When(stoppedAt.Value);
            if (compact && last != null && state != EngineState.Starting && state != EngineState.NotAnswering)
                since = MiniStats(last);
            sinceText.Text = since;

            problemText.Text = lastProblem ?? "";
            problemText.Foreground = new SolidColorBrush(th.Critical);
            problemText.Visibility = string.IsNullOrEmpty(lastProblem) || state == EngineState.Running ? Visibility.Collapsed : Visibility.Visible;

            bool up = IsUp();
            bool canAct = !acting && pendingConfirm == null && state != EngineState.Stopping && state != EngineState.Unknown;
            bool restartable = state == EngineState.Running || state == EngineState.NotAnswering;
            powerBtn.IsEnabled = canAct;
            restartBtn.IsEnabled = canAct && restartable;
            restartBtn.Visibility = !compact && (restartable || state == EngineState.Stopping) ? Visibility.Visible : Visibility.Collapsed;
            powerBtn.Visibility = compact ? Visibility.Collapsed : Visibility.Visible;
            ((TextBlock)powerBtn.Child).Text = up || state == EngineState.Stopping ? "" : "";
            powerBtn.ToolTip = up ? "Stop the engine" : "Start the engine";
            SetPrimary(powerBtn, !up && state != EngineState.Stopping);
            SetPrimary(restartBtn, false);

            confirmRow.Visibility = pendingConfirm == null ? Visibility.Collapsed : Visibility.Visible;
            if (pendingConfirm != null)
            {
                bool stop = pendingConfirm == "stop";
                confirmText.Text = stop ? "Stop watching cameras?" : "Restart? Cameras pause briefly.";
                ((TextBlock)confirmGo.Child).Text = stop ? "Stop" : "Restart";
                SetPrimary(confirmGo, true);
                SetPrimary(confirmCancel, false);
            }

            var s = last;
            if (s == null) return;
            if (s.Cpu.HasValue) cpuR.Set(s.Cpu.Value / 100.0, Pct(s.Cpu.Value), "Processor " + Pct(s.Cpu.Value));
            else cpuR.Set(0, "…", "Processor: measuring");
            double memF = s.MemTotalGb > 0 ? s.MemUsedGb / s.MemTotalGb : 0;
            memR.Set(memF, Pct(memF * 100), "Memory " + Gb(s.MemUsedGb) + " of " + Gb(s.MemTotalGb) + " GB in use");
            if (s.GpuPct.HasValue)
            {
                string tip = "Graphics " + Pct(s.GpuPct.Value);
                if (s.GpuTotalGb.HasValue && s.GpuTotalGb.Value > 0)
                    tip += "\nVideo memory " + Gb(s.GpuUsedGb.Value) + " of " + Gb(s.GpuTotalGb.Value) + " GB";
                gpuR.Set(s.GpuPct.Value / 100.0, Pct(s.GpuPct.Value), tip);
            }
            else if (s.GpuMissing == null) gpuR.Set(0, "…", "Graphics: measuring");
            else gpuR.Set(0, "–", "Graphics: " + s.GpuMissing);
        }

        // The minimised view's second line: the three readings as words.
        static string MiniStats(Sample s)
        {
            var parts = new List<string>();
            parts.Add("CPU " + (s.Cpu.HasValue ? Pct(s.Cpu.Value) : "…"));
            if (s.MemTotalGb > 0) parts.Add("RAM " + Pct(s.MemUsedGb / s.MemTotalGb * 100));
            if (s.GpuPct.HasValue) parts.Add("GPU " + Pct(s.GpuPct.Value));
            return string.Join("   ", parts);
        }

        void SetCompact(bool on)
        {
            compact = on;
            if (on) pendingConfirm = null;
            rest.Visibility = on ? Visibility.Collapsed : Visibility.Visible;
            ((TextBlock)sizeBtn.Child).Text = on ? "" : "";
            sizeBtn.ToolTip = on ? "Show more" : "Minimise";
            WriteSetting("Compact", on ? 1 : 0);
            Render();
        }

        static string Pct(double v) { return Math.Round(v).ToString("0", CultureInfo.InvariantCulture) + "%"; }
        static string Gb(double v) { return v.ToString("0.0", CultureInfo.InvariantCulture); }

        static string When(DateTime t)
        {
            string clock = t.ToString("HH:mm", CultureInfo.InvariantCulture);
            if (t.Date == DateTime.Today) return clock;
            if (t.Date == DateTime.Today.AddDays(-1)) return clock + " yesterday";
            return clock + ", " + t.ToString("d MMM", CultureInfo.InvariantCulture);
        }

        void Breathe(bool on)
        {
            if (on && breathe == null)
            {
                if (!SystemParameters.ClientAreaAnimation) return;
                var a = new DoubleAnimation(1, 0.3, TimeSpan.FromMilliseconds(900))
                {
                    AutoReverse = true, RepeatBehavior = RepeatBehavior.Forever,
                    EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut },
                };
                breathe = new Storyboard();
                Storyboard.SetTarget(a, dot);
                Storyboard.SetTargetProperty(a, new PropertyPath(UIElement.OpacityProperty));
                breathe.Children.Add(a);
                breathe.Begin(this, true);
            }
            else if (!on && breathe != null)
            {
                breathe.Stop(this);
                breathe = null;
                dot.Opacity = 1;
            }
        }

        // ------------------------------------------------------------ actions

        void Ask(string what) { pendingConfirm = what; Render(); }

        void Confirmed()
        {
            string what = pendingConfirm;
            pendingConfirm = null;
            if (what == "stop") DoStop(false);
            else if (what == "restart") DoStop(true);
            Render();
        }

        async void StartAfterFirstProbe()
        {
            // At sign-in the engine may already be up (started by the desktop icon).
            while (last == null) await Task.Delay(300);
            if (!last.Answers && !last.EngineProcess && !IsUp()) DoStart();
        }

        void DoStart()
        {
            if (!LogAction("start")) return;
            lastProblem = null;
            try
            {
                string ps1 = System.IO.Path.Combine(root, "launch.ps1");
                // The engine's own output goes to a file: a hidden window has no screen to print on.
                string cmd = "& '" + ps1.Replace("'", "''") + "' -NoBrowser *> '" + engineLog.Replace("'", "''") + "'";
                var psi = new ProcessStartInfo("powershell.exe",
                    "-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command \"" + cmd.Replace("\"", "\\\"") + "\"")
                {
                    UseShellExecute = false, CreateNoWindow = true, WorkingDirectory = root,
                };
                launcher = Process.Start(psi);
                launchAnswered = false;
                startSeen = DateTime.Now;
                stoppedAt = null;
                state = EngineState.Starting;
                actionStarted = DateTime.Now;
            }
            catch (Exception e)
            {
                state = EngineState.Failed;
                lastProblem = "It could not be started: " + e.Message;
                LogAction("start failed: " + e.Message);
            }
            Render();
        }

        async void DoStop(bool thenStart)
        {
            if (!LogAction(thenStart ? "restart" : "stop")) return;
            acting = true;
            state = EngineState.Stopping;
            lastProblem = null;
            Render();
            string problem = await Task.Run(new Func<string>(delegate
            {
                // 1. The launcher this card started: ending it ends everything in its job.
                if (launcher != null && !HasExited(launcher))
                {
                    try { launcher.Kill(); launcher.WaitForExit(5000); } catch { }
                }
                // 2. Whatever else holds the ports - an engine started from the desktop icon too.
                string down = RunHidden("powershell.exe", "-NoProfile -NonInteractive -ExecutionPolicy Bypass -File \"" +
                                        System.IO.Path.Combine(root, "dev.ps1") + "\" down", 60000);
                for (int i = 0; i < 30; i++)
                {
                    if (!Probe.Answers()) return null;
                    Thread.Sleep(1000);
                }
                return "It was asked to stop but still answers. " + (down ?? "");
            }));
            launcher = null;
            acting = false;
            if (problem != null)
            {
                state = EngineState.Running;
                lastProblem = problem.Trim();
                LogAction("stop failed: " + lastProblem);
                Render();
                return;
            }
            state = EngineState.Stopped;
            stoppedAt = DateTime.Now;
            LogAction("engine stopped");
            if (thenStart) DoStart(); else Render();
        }

        static string RunHidden(string exe, string args, int ms)
        {
            try
            {
                var p = Process.Start(new ProcessStartInfo(exe, args)
                {
                    UseShellExecute = false, CreateNoWindow = true,
                    RedirectStandardOutput = true, RedirectStandardError = true,
                });
                var err = p.StandardError.ReadToEndAsync();
                p.StandardOutput.ReadToEnd();
                if (!p.WaitForExit(ms)) { try { p.Kill(); } catch { } return "The clean-up step took too long."; }
                return p.ExitCode == 0 ? null : err.Result;
            }
            catch (Exception e) { return e.Message; }
        }

        static bool HasExited(Process p) { try { return p.HasExited; } catch { return true; } }
        static string SafeExit(Process p) { try { return p.ExitCode.ToString(); } catch { return "unknown"; } }

        bool LogAction(string what)
        {
            try
            {
                File.AppendAllText(actionLog, DateTime.Now.ToString("yyyy-MM-ddTHH:mm:sszzz", CultureInfo.InvariantCulture) +
                                              " widget: " + what + " by " + Environment.UserName + Environment.NewLine);
                return true;
            }
            catch (Exception e)
            {
                lastProblem = "Could not write to " + actionLog + ", so nothing was done (" + e.Message + ").";
                Render();
                return false;
            }
        }

        void OpenLog()
        {
            string target = File.Exists(engineLog) ? engineLog : actionLog;
            if (!File.Exists(target)) { lastProblem = "No log yet: the engine was not started from here."; Render(); return; }
            try { Process.Start(new ProcessStartInfo(target) { UseShellExecute = true }); }
            catch (Exception e) { lastProblem = "The log could not be opened: " + e.Message; Render(); }
        }

        void OpenUrl(string url)
        {
            if (state != EngineState.Running) { lastProblem = "The console opens once the engine is running."; Render(); return; }
            try { Process.Start(new ProcessStartInfo(url) { UseShellExecute = true }); }
            catch (Exception e) { lastProblem = "The console could not be opened: " + e.Message; Render(); }
        }

        // ----------------------------------------------------------- settings

        static int ReadSetting(string name, int fallback)
        {
            try
            {
                using (var k = Registry.CurrentUser.OpenSubKey(SettingsKey))
                {
                    object v = k == null ? null : k.GetValue(name);
                    return v is int ? (int)v : fallback;
                }
            }
            catch { return fallback; }
        }

        static void WriteSetting(string name, int value)
        {
            try { using (var k = Registry.CurrentUser.CreateSubKey(SettingsKey)) k.SetValue(name, value, RegistryValueKind.DWord); }
            catch { }
        }
    }

    // ------------------------------------------------------------ the rings

    sealed class Ring
    {
        public readonly StackPanel Root;
        readonly WidgetWindow w;
        readonly Ellipse track;
        readonly System.Windows.Shapes.Path arc;
        readonly TextBlock value, label;
        double fraction, shown;
        const double D = 46, Stroke = 4;

        public Ring(WidgetWindow w, string name)
        {
            this.w = w;
            Root = new StackPanel { HorizontalAlignment = HorizontalAlignment.Center, Background = Brushes.Transparent };
            var g = new Grid { Width = D, Height = D };
            track = new Ellipse { StrokeThickness = Stroke, Width = D, Height = D };
            arc = new System.Windows.Shapes.Path { StrokeThickness = Stroke, StrokeStartLineCap = PenLineCap.Round, StrokeEndLineCap = PenLineCap.Round };
            value = new TextBlock
            {
                Text = "…", FontSize = 12, FontWeight = FontWeights.SemiBold,
                FontFamily = new FontFamily("Segoe UI Variable Display, Segoe UI"),
                HorizontalAlignment = HorizontalAlignment.Center, VerticalAlignment = VerticalAlignment.Center,
            };
            g.Children.Add(track); g.Children.Add(arc); g.Children.Add(value);
            label = new TextBlock
            {
                Text = name, FontSize = 11, Margin = new Thickness(0, 5, 0, 0),
                FontFamily = new FontFamily("Segoe UI Variable Text, Segoe UI"), HorizontalAlignment = HorizontalAlignment.Center,
            };
            Root.Children.Add(g); Root.Children.Add(label);
        }

        public void Set(double f, string text, string tip)
        {
            fraction = Math.Max(0, Math.Min(1, f));
            value.Text = text;
            Root.ToolTip = tip;
            Repaint();
            // ease toward the new reading so the ring moves instead of jumping
            shown = shown + (fraction - shown) * 0.6;
            if (Math.Abs(shown - fraction) < 0.01 || !SystemParameters.ClientAreaAnimation) shown = fraction;
            Draw(shown);
        }

        public void Repaint()
        {
            var t = w.T;
            track.Stroke = new SolidColorBrush(t.Track);
            arc.Stroke = new SolidColorBrush(fraction >= 0.9 ? t.Caution : t.Accent);
            value.Foreground = new SolidColorBrush(t.Text);
            label.Foreground = new SolidColorBrush(t.Secondary);
        }

        void Draw(double f)
        {
            if (f <= 0.001) { arc.Data = null; return; }
            f = Math.Min(f, 0.9999);
            double r = (D - Stroke) / 2, cx = D / 2, cy = D / 2;
            double a = f * 2 * Math.PI;
            var start = new Point(cx, cy - r);
            var end = new Point(cx + r * Math.Sin(a), cy - r * Math.Cos(a));
            var fig = new PathFigure { StartPoint = start, IsClosed = false };
            fig.Segments.Add(new ArcSegment(end, new Size(r, r), 0, f > 0.5, SweepDirection.Clockwise, true));
            var geo = new PathGeometry();
            geo.Figures.Add(fig);
            arc.Data = geo;
        }
    }

    // ----------------------------------------------------- the Fluent switch

    sealed class Toggle
    {
        public readonly Border Root;
        public event Action<bool> Changed;
        readonly WidgetWindow w;
        readonly Ellipse knob;
        readonly TranslateTransform move = new TranslateTransform();
        bool on;

        public Toggle(WidgetWindow w, bool on)
        {
            this.w = w;
            this.on = on;
            knob = new Ellipse { Width = 12, Height = 12, HorizontalAlignment = HorizontalAlignment.Left, VerticalAlignment = VerticalAlignment.Center, RenderTransform = move };
            Root = new Border
            {
                Width = 40, Height = 20, CornerRadius = new CornerRadius(10), BorderThickness = new Thickness(1),
                Child = knob, Cursor = Cursors.Hand, Focusable = true, Padding = new Thickness(3, 0, 3, 0),
                ToolTip = "Also needs this widget to start at sign-in, which tools\\install-widget.ps1 sets up",
            };
            Root.MouseLeftButtonUp += delegate { Flip(); };
            Root.KeyDown += delegate(object s, KeyEventArgs e) { if (e.Key == Key.Space || e.Key == Key.Enter) { Flip(); e.Handled = true; } };
            Repaint();
        }

        void Flip()
        {
            on = !on;
            Repaint();
            if (Changed != null) Changed(on);
        }

        public void Repaint()
        {
            var t = w.T;
            double x = on ? 40 - 2 - 6 - 12 : 0;
            if (SystemParameters.ClientAreaAnimation)
                move.BeginAnimation(TranslateTransform.XProperty, new DoubleAnimation(x, TimeSpan.FromMilliseconds(160))
                { EasingFunction = new CubicEase { EasingMode = EasingMode.EaseOut } });
            else move.X = x;
            if (on)
            {
                Root.Background = new SolidColorBrush(t.Accent);
                Root.BorderBrush = new SolidColorBrush(t.Accent);
                knob.Fill = new SolidColorBrush(t.OnAccent);
            }
            else
            {
                Root.Background = new SolidColorBrush(t.Dark ? Color.FromArgb(0x10, 0, 0, 0) : Color.FromArgb(0x06, 0, 0, 0));
                Root.BorderBrush = new SolidColorBrush(t.Secondary);
                knob.Fill = new SolidColorBrush(t.Secondary);
            }
        }
    }

    // ----------------------------------------------------- what is measured
    //
    // The same sources Task Manager uses, so the two never disagree:
    //   CPU     Processor Information(_Total)\% Processor Utility  (clock-speed aware)
    //   Memory  total minus available physical memory
    //   GPU     GPU Engine(*)\Utilization Percentage, summed per engine, busiest engine
    //           of the graphics card with the most dedicated memory in use
    //   VRAM    GPU Adapter Memory(*)\Dedicated Usage of that card; its size from nvidia-smi
    // Counters are added by their ENGLISH names (PdhAddEnglishCounter), so an Arabic
    // Windows reads them too. When a counter is missing, an older source is used
    // and nothing is invented.

    static class Probe
    {
        [StructLayout(LayoutKind.Sequential)]
        struct FILETIME { public uint Low, High; public ulong V { get { return ((ulong)High << 32) | Low; } } }

        [StructLayout(LayoutKind.Sequential)]
        class MEMORYSTATUSEX
        {
            public uint dwLength = (uint)Marshal.SizeOf(typeof(MEMORYSTATUSEX));
            public uint dwMemoryLoad;
            public ulong ullTotalPhys, ullAvailPhys, ullTotalPageFile, ullAvailPageFile, ullTotalVirtual, ullAvailVirtual, ullAvailExtendedVirtual;
        }

        [StructLayout(LayoutKind.Explicit)]
        struct PdhValue { [FieldOffset(0)] public uint Status; [FieldOffset(8)] public double Double; }

        [DllImport("kernel32.dll")] static extern bool GetSystemTimes(out FILETIME idle, out FILETIME kernel, out FILETIME user);
        [DllImport("kernel32.dll")] static extern bool GlobalMemoryStatusEx([In, Out] MEMORYSTATUSEX m);
        [DllImport("iphlpapi.dll")] static extern uint GetExtendedTcpTable(IntPtr table, ref int size, bool order, int af, int cls, uint reserved);
        [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhOpenQuery(string source, IntPtr user, out IntPtr query);
        [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhAddEnglishCounter(IntPtr query, string path, IntPtr user, out IntPtr counter);
        [DllImport("pdh.dll")] static extern uint PdhCollectQueryData(IntPtr query);
        [DllImport("pdh.dll")] static extern uint PdhGetFormattedCounterValue(IntPtr counter, uint format, IntPtr type, out PdhValue value);
        [DllImport("pdh.dll", CharSet = CharSet.Unicode)] static extern uint PdhGetFormattedCounterArray(IntPtr counter, uint format, ref uint size, out uint count, IntPtr buffer);

        const uint PDH_FMT_DOUBLE = 0x200, PDH_FMT_NOCAP100 = 0x8000, PDH_MORE_DATA = 0x800007D2;

        static ulong prevIdle, prevTotal;
        static bool pdhTried;
        static IntPtr query, cpuCounter, engineCounter, vramCounter;
        static bool collectedOnce;
        static double? vramTotalGb;
        static bool smiTried;

        public static Sample Take()
        {
            var s = new Sample();
            s.Answers = Answers();
            if (s.Answers) s.Since = ListenerStart(8000);
            else FindEngine(s);

            OpenCounters();
            bool fresh = false;
            if (query != IntPtr.Zero && PdhCollectQueryData(query) == 0)
            {
                fresh = collectedOnce;   // rates need two readings
                collectedOnce = true;
            }

            double cpu;
            if (fresh && cpuCounter != IntPtr.Zero && Single(cpuCounter, out cpu)) s.Cpu = Math.Max(0, Math.Min(100, cpu));
            else s.Cpu = BusyTime();

            var m = new MEMORYSTATUSEX();
            if (GlobalMemoryStatusEx(m))
            {
                s.MemTotalGb = m.ullTotalPhys / 1073741824.0;
                s.MemUsedGb = (m.ullTotalPhys - m.ullAvailPhys) / 1073741824.0;
            }

            Gpu(s, fresh);
            return s;
        }

        static void OpenCounters()
        {
            if (pdhTried) return;
            pdhTried = true;
            if (PdhOpenQuery(null, IntPtr.Zero, out query) != 0) { query = IntPtr.Zero; return; }
            if (PdhAddEnglishCounter(query, @"\Processor Information(_Total)\% Processor Utility", IntPtr.Zero, out cpuCounter) != 0) cpuCounter = IntPtr.Zero;
            if (PdhAddEnglishCounter(query, @"\GPU Engine(*)\Utilization Percentage", IntPtr.Zero, out engineCounter) != 0) engineCounter = IntPtr.Zero;
            if (PdhAddEnglishCounter(query, @"\GPU Adapter Memory(*)\Dedicated Usage", IntPtr.Zero, out vramCounter) != 0) vramCounter = IntPtr.Zero;
        }

        static bool Single(IntPtr counter, out double v)
        {
            PdhValue pv;
            v = 0;
            if (PdhGetFormattedCounterValue(counter, PDH_FMT_DOUBLE, IntPtr.Zero, out pv) != 0 || pv.Status > 1) return false;
            v = pv.Double;
            return true;
        }

        static List<KeyValuePair<string, double>> Array(IntPtr counter, uint format)
        {
            var list = new List<KeyValuePair<string, double>>();
            uint size = 0, count;
            uint rc = PdhGetFormattedCounterArray(counter, format, ref size, out count, IntPtr.Zero);
            if (rc != PDH_MORE_DATA || size == 0) return list;
            IntPtr buf = Marshal.AllocHGlobal((int)size);
            try
            {
                if (PdhGetFormattedCounterArray(counter, format, ref size, out count, buf) != 0) return list;
                int item = IntPtr.Size + 16;   // name pointer, then the 16-byte value
                for (int i = 0; i < count; i++)
                {
                    IntPtr row = IntPtr.Add(buf, i * item);
                    string name = Marshal.PtrToStringUni(Marshal.ReadIntPtr(row));
                    uint status = (uint)Marshal.ReadInt32(row, IntPtr.Size);
                    if (status > 1 || name == null) continue;
                    double v = BitConverter.Int64BitsToDouble(Marshal.ReadInt64(row, IntPtr.Size + 8));
                    list.Add(new KeyValuePair<string, double>(name, v));
                }
            }
            finally { Marshal.FreeHGlobal(buf); }
            return list;
        }

        // "pid_123_luid_0x00000000_0x0000D1A3_phys_0_eng_3_engtype_3D" -> "luid_0x00000000_0x0000D1A3_phys_0"
        static string Adapter(string instance)
        {
            int a = instance.IndexOf("luid_", StringComparison.Ordinal);
            if (a < 0) return null;
            int e = instance.IndexOf("_eng_", a, StringComparison.Ordinal);
            return e < 0 ? instance.Substring(a) : instance.Substring(a, e - a);
        }

        static string Engine(string instance)
        {
            int a = instance.IndexOf("luid_", StringComparison.Ordinal);
            int t = instance.IndexOf("_engtype_", StringComparison.Ordinal);
            return a < 0 ? null : t < 0 ? instance.Substring(a) : instance.Substring(a, t - a);
        }

        static void Gpu(Sample s, bool fresh)
        {
            if (!smiTried) { smiTried = true; SmiTotal(); }

            if (engineCounter == IntPtr.Zero || vramCounter == IntPtr.Zero)
            {
                s.GpuMissing = "Windows has no graphics counters on this PC";
                return;
            }

            // The graphics card = the adapter with the most dedicated memory in use.
            string card = null;
            double cardBytes = -1;
            foreach (var kv in Array(vramCounter, PDH_FMT_DOUBLE | PDH_FMT_NOCAP100))
            {
                string ad = Adapter(kv.Key);
                if (ad != null && kv.Value > cardBytes) { card = ad; cardBytes = kv.Value; }
            }
            if (card == null) { s.GpuMissing = "no graphics card reported"; return; }
            s.GpuUsedGb = cardBytes / 1073741824.0;
            s.GpuTotalGb = vramTotalGb;

            if (!fresh) return;   // first reading: utilisation needs a second sample
            var perEngine = new Dictionary<string, double>();
            foreach (var kv in Array(engineCounter, PDH_FMT_DOUBLE | PDH_FMT_NOCAP100))
            {
                if (Adapter(kv.Key) != card) continue;
                string eng = Engine(kv.Key);
                double sum;
                perEngine.TryGetValue(eng, out sum);
                perEngine[eng] = sum + kv.Value;
            }
            double busiest = 0;
            foreach (var v in perEngine.Values) busiest = Math.Max(busiest, v);
            s.GpuPct = Math.Max(0, Math.Min(100, busiest));
        }

        // The card's size. Windows' counters give usage, not size; nvidia-smi knows it.
        static void SmiTotal()
        {
            string smi = System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.System), "nvidia-smi.exe");
            if (!File.Exists(smi)) return;
            try
            {
                var p = Process.Start(new ProcessStartInfo(smi, "--query-gpu=memory.total --format=csv,noheader,nounits")
                {
                    UseShellExecute = false, CreateNoWindow = true, RedirectStandardOutput = true,
                });
                string line = p.StandardOutput.ReadLine();
                p.WaitForExit(3000);
                double mib;
                if (double.TryParse((line ?? "").Trim(), NumberStyles.Float, CultureInfo.InvariantCulture, out mib) && mib > 0)
                    vramTotalGb = mib / 1024.0;
            }
            catch { }
        }

        // An engine process, however it was started: the same match `dev.ps1 down` uses.
        static void FindEngine(Sample s)
        {
            try
            {
                using (var q = new System.Management.ManagementObjectSearcher(
                    "SELECT ProcessId, CommandLine, CreationDate FROM Win32_Process WHERE Name LIKE 'python%'"))
                using (var found = q.Get())
                {
                    foreach (System.Management.ManagementBaseObject p in found)
                    {
                        string cmd = p["CommandLine"] as string;
                        if (cmd == null) continue;
                        if (cmd.IndexOf("serve.py", StringComparison.OrdinalIgnoreCase) < 0 &&
                            cmd.IndexOf("vg.api.app", StringComparison.OrdinalIgnoreCase) < 0) continue;
                        s.EngineProcess = true;
                        string made = p["CreationDate"] as string;
                        if (made != null) s.ProcessStart = System.Management.ManagementDateTimeConverter.ToDateTime(made);
                        return;
                    }
                }
            }
            catch { }
        }

        // Fallback when the Processor Utility counter is missing: plain busy time.
        static double? BusyTime()
        {
            FILETIME idle, kernel, user;
            if (!GetSystemTimes(out idle, out kernel, out user)) return null;
            ulong total = kernel.V + user.V; // kernel time includes idle
            double? r = null;
            if (prevTotal != 0 && total > prevTotal)
                r = Math.Max(0, Math.Min(100, (1.0 - (double)(idle.V - prevIdle) / (total - prevTotal)) * 100));
            prevIdle = idle.V; prevTotal = total;
            return r;
        }

        public static bool Answers()
        {
            try
            {
                var rq = (HttpWebRequest)WebRequest.Create("http://127.0.0.1:8000/healthz");
                rq.Timeout = 1500; rq.ReadWriteTimeout = 1500; rq.Proxy = null;
                using (var rs = (HttpWebResponse)rq.GetResponse()) return (int)rs.StatusCode == 200;
            }
            catch { return false; }
        }

        // The start time of whatever process is listening on the engine's port.
        static DateTime? ListenerStart(int port)
        {
            int size = 0;
            const int AF_INET = 2, TCP_TABLE_OWNER_PID_LISTENER = 3;
            GetExtendedTcpTable(IntPtr.Zero, ref size, false, AF_INET, TCP_TABLE_OWNER_PID_LISTENER, 0);
            if (size <= 0) return null;
            IntPtr buf = Marshal.AllocHGlobal(size);
            try
            {
                if (GetExtendedTcpTable(buf, ref size, false, AF_INET, TCP_TABLE_OWNER_PID_LISTENER, 0) != 0) return null;
                int n = Marshal.ReadInt32(buf);
                for (int i = 0; i < n; i++)
                {
                    IntPtr row = IntPtr.Add(buf, 4 + i * 24);   // state, localAddr, localPort, remoteAddr, remotePort, pid
                    int rawPort = Marshal.ReadInt32(row, 8);
                    int p = ((rawPort & 0xFF) << 8) | ((rawPort >> 8) & 0xFF);
                    if (p != port) continue;
                    int pid = Marshal.ReadInt32(row, 20);
                    try { using (var proc = Process.GetProcessById(pid)) return proc.StartTime; }
                    catch { return null; }
                }
                return null;
            }
            finally { Marshal.FreeHGlobal(buf); }
        }
    }
}
