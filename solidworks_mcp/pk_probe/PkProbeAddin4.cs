// In-process PK_DEBUG white-box probe add-in for SOLIDWORKS (ISwAddin).
// Strictly read-only + recording switch: PK_DEBUG_report_start/stop,
// PK_SESSION_ask/set_journalling, and Win32 module queries.
// NO topology-writing PK_* calls.
//
// Exposes COM-visible (IDispatch) methods retrieved from the out-of-process worker via:
//   probe = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06}")
// Every call is marshalled onto the SolidWorks main UI/STA thread via Control.BeginInvoke.

using System;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swpublished;

[assembly: ComVisible(true)]

[ComVisible(true)]
[Guid("7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F06")]
[ProgId("PkProbe.Addin4")]
[ClassInterface(ClassInterfaceType.AutoDispatch)]
public class PkProbeAddin4 : ISwAddin
{
    const string LogDir = @"C:\sw_mcp\pk_probe";
    ISldWorks app;
    Control ui;
    byte prevJ = 0;

    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern IntPtr GetModuleHandleW(string name);

    [DllImport("kernel32", CharSet = CharSet.Ansi, SetLastError = true)]
    static extern IntPtr GetProcAddress(IntPtr h, string name);

    [DllImport("kernel32", CharSet = CharSet.Unicode, SetLastError = true)]
    static extern uint GetModuleFileNameW(IntPtr h, StringBuilder sb, uint n);

    [DllImport("kernel32")]
    static extern uint GetCurrentThreadId();

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int StartD(byte[] key, IntPtr opts);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int StopD();

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int AskJD(IntPtr outByte);

    [UnmanagedFunctionPointer(CallingConvention.Cdecl)]
    delegate int SetJD(byte v);

    public bool ConnectToSW(object ThisSW, int Cookie)
    {
        app = (ISldWorks)ThisSW;
        app.SetAddinCallbackInfo2(0, this, Cookie);
        ui = new Control();
        IntPtr uiH = ui.Handle; // Force handle creation on the SW main thread
        try
        {
            Directory.CreateDirectory(LogDir);
            File.AppendAllText(
                Path.Combine(LogDir, "addin.log"),
                DateTime.Now.ToString("HH:mm:ss.fff") + " Addin4 ConnectToSW tid=" + GetCurrentThreadId() + "\r\n"
            );
        }
        catch { }
        return true;
    }

    public bool DisconnectFromSW()
    {
        try { StopSafe(); } catch { }
        app = null;
        return true;
    }

    static IntPtr Mod()
    {
        IntPtr h = GetModuleHandleW("PSKERNEL.dll");
        if (h == IntPtr.Zero) throw new Exception("PSKERNEL.dll not loaded in this process");
        return h;
    }

    static T Fn<T>(IntPtr h, string name) where T : class
    {
        IntPtr p = GetProcAddress(h, name);
        if (p == IntPtr.Zero) throw new Exception("export not found: " + name);
        return Marshal.GetDelegateForFunctionPointer(p, typeof(T)) as T;
    }

    string PingCore()
    {
        return "pong tid=" + GetCurrentThreadId() + " pid=" + Process.GetCurrentProcess().Id;
    }

    string InfoCore()
    {
        try
        {
            IntPtr h = Mod();
            StringBuilder sb = new StringBuilder(512);
            GetModuleFileNameW(h, sb, 512);
            IntPtr buf = Marshal.AllocHGlobal(8);
            Marshal.WriteInt64(buf, 0);
            int e = Fn<AskJD>(h, "PK_SESSION_ask_journalling")(buf);
            byte j = Marshal.ReadByte(buf);
            Marshal.FreeHGlobal(buf);
            return "INFO tid=" + GetCurrentThreadId()
                + " module=" + sb
                + " ask_journalling_err=" + e
                + " journalling=" + j
                + " start_addr=" + (GetProcAddress(h, "PK_DEBUG_report_start") != IntPtr.Zero)
                + " stop_addr=" + (GetProcAddress(h, "PK_DEBUG_report_stop") != IntPtr.Zero);
        }
        catch (Exception ex) { return "INFO_FAIL " + ex.Message; }
    }

    string StartCore(string key, int transmit)
    {
        try
        {
            IntPtr h = Mod();
            // Flush any stale PK_DEBUG session from an interrupted prior run
            try { Fn<StopD>(h, "PK_DEBUG_report_stop")(); } catch { }

            IntPtr buf = Marshal.AllocHGlobal(8);
            Marshal.WriteInt64(buf, 0);
            Fn<AskJD>(h, "PK_SESSION_ask_journalling")(buf);
            prevJ = Marshal.ReadByte(buf);
            Marshal.FreeHGlobal(buf);
            if (prevJ != 0) Fn<SetJD>(h, "PK_SESSION_set_journalling")(0);

            // PK_DEBUG_o_t layout:
            //   int   o_t_version          (offset 0, = 1)
            //   ubyte transmit_parts       (offset 4, = 0 or 1)
            //   ubyte output_as_journal    (offset 5, = 0)
            //   ubyte output_binary_parts  (offset 6, = 0)
            //   ubyte pad + guard[64]      (zero-filled)
            IntPtr opts = Marshal.AllocHGlobal(80);
            for (int i = 0; i < 80; i += 8) Marshal.WriteInt64(opts, i, 0);
            Marshal.WriteInt32(opts, 0, 1);
            Marshal.WriteByte(opts, 4, (byte)(transmit != 0 ? 1 : 0));

            byte[] kb = Encoding.UTF8.GetBytes(key + "\0");
            int err = Fn<StartD>(h, "PK_DEBUG_report_start")(kb, opts);
            Marshal.FreeHGlobal(opts);
            return "START tid=" + GetCurrentThreadId()
                + " key=" + key
                + " transmit=" + (transmit != 0 ? 1 : 0)
                + " prev_journalling=" + prevJ
                + " err=" + err;
        }
        catch (Exception ex) { return "START_FAIL " + ex.Message; }
    }

    string StopSafe()
    {
        IntPtr h = Mod();
        int err = Fn<StopD>(h, "PK_DEBUG_report_stop")();
        if (prevJ != 0) Fn<SetJD>(h, "PK_SESSION_set_journalling")(1);
        string r = "STOP tid=" + GetCurrentThreadId() + " err=" + err + " restored_journalling=" + prevJ;
        prevJ = 0;
        return r;
    }

    string StopCore()
    {
        try { return StopSafe(); }
        catch (Exception ex) { return "STOP_FAIL " + ex.Message; }
    }

    string OnUi(Func<string> f)
    {
        try
        {
            if (ui == null || !ui.IsHandleCreated) return "NO_UI_THREAD";
            if (!ui.InvokeRequired) return f();
            IAsyncResult ar = ui.BeginInvoke(f);
            if (!ar.AsyncWaitHandle.WaitOne(20000)) return "TIMEOUT_waiting_for_SW_main_thread";
            return (string)ui.EndInvoke(ar);
        }
        catch (Exception ex) { return "UI_FAIL " + ex.Message; }
    }

    public string Ping() { return OnUi(() => PingCore()); }
    public string Info() { return OnUi(() => InfoCore()); }
    public string Start(string key, int transmit) { return OnUi(() => StartCore(key, transmit)); }
    public string Stop() { return OnUi(() => StopCore()); }
}
