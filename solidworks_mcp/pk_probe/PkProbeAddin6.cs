// In-process PartDoc event probe add-in for SOLIDWORKS (ISwAddin).
// Subscribes to 22 DPartDocEvents_Event callbacks strictly on the SolidWorks main thread.
// Introspects AddItemNotify (feature + sub-features), ConfigurationChangeNotify
// (IDimension / IDisplayDimension / IFeature), DimensionChangeNotify, Regen/Rebuild,
// CustomProperty, Suppression, and Undo events. Strictly read-only (no model writes).
//
// Retrieved from the out-of-process worker via:
//   ev = sw.GetAddInObject("{7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08}")

using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Runtime.InteropServices;
using System.Text;
using System.Windows.Forms;
using SolidWorks.Interop.sldworks;
using SolidWorks.Interop.swpublished;

[assembly: ComVisible(true)]

[ComVisible(true)]
[Guid("7E3A9C41-5B2D-4F6A-9D18-2C4E8A1B6F08")]
[ProgId("PkProbe.Addin6")]
[ClassInterface(ClassInterfaceType.AutoDispatch)]
public class PkProbeAddin6 : ISwAddin
{
    const string LogDir = @"C:\sw_mcp\pk_probe";
    const int MaxEvents = 5000;

    ISldWorks app;
    PartDoc attachedPart;
    string attachedTitle = "";
    Control ui;

    readonly object logLock = new object();
    readonly List<string> events = new List<string>();
    readonly Stopwatch swTimer = new Stopwatch();
    int seq = 0;

    [DllImport("kernel32")]
    static extern uint GetCurrentThreadId();

    public bool ConnectToSW(object ThisSW, int Cookie)
    {
        app = (ISldWorks)ThisSW;
        app.SetAddinCallbackInfo2(0, this, Cookie);
        ui = new Control();
        IntPtr uiH = ui.Handle; // Force handle creation on the SW main thread
        swTimer.Start();
        try
        {
            Directory.CreateDirectory(LogDir);
            File.AppendAllText(
                Path.Combine(LogDir, "addin.log"),
                DateTime.Now.ToString("HH:mm:ss.fff") + " Addin6 ConnectToSW tid=" + GetCurrentThreadId() + "\r\n"
            );
        }
        catch { }
        return true;
    }

    public bool DisconnectFromSW()
    {
        try { DetachCore(); } catch { }
        app = null;
        return true;
    }

    void Log(string evt, string detail)
    {
        lock (logLock)
        {
            if (events.Count >= MaxEvents) return;
            seq++;
            long ms = swTimer.ElapsedMilliseconds;
            events.Add(seq + "|" + ms + "|" + evt + "|" + detail);
        }
    }

    string DescribeObj(object obj)
    {
        if (obj == null) return "null";
        try
        {
            IDimension dm = obj as IDimension;
            if (dm != null)
            {
                double val = 0;
                try { val = dm.SystemValue; } catch { }
                return "IDim(" + dm.FullName + " sys=" + val.ToString("G6") + ")";
            }
        }
        catch { }
        try
        {
            IDisplayDimension dd = obj as IDisplayDimension;
            if (dd != null)
            {
                string fn = "";
                try
                {
                    IDimension dm2 = dd.GetDimension2(0) as IDimension;
                    if (dm2 != null) fn = dm2.FullName + " sys=" + dm2.SystemValue.ToString("G6");
                }
                catch { }
                return "IDispDim(" + fn + ")";
            }
        }
        catch { }
        try
        {
            IFeature f = obj as IFeature;
            if (f != null) return "IFeat(" + f.Name + " id=" + f.GetID() + " type=" + f.GetTypeName2() + ")";
        }
        catch { }
        try { return "Type(" + obj.GetType().FullName + ")"; } catch { return "unknown"; }
    }

    int OnAddItem(int entityType, string itemName)
    {
        try
        {
            string extra = "";
            if (attachedPart != null && entityType == 3 && !string.IsNullOrEmpty(itemName))
            {
                try
                {
                    IFeature f = attachedPart.FeatureByName(itemName) as IFeature;
                    if (f != null)
                    {
                        int fid = f.GetID();
                        string ftype = "";
                        try { ftype = f.GetTypeName2(); } catch { }
                        List<string> subs = new List<string>();
                        try
                        {
                            IFeature sf = f.GetFirstSubFeature() as IFeature;
                            int sc = 0;
                            while (sf != null && sc < 20)
                            {
                                subs.Add(sf.Name + "(" + sf.GetID() + ":" + sf.GetTypeName2() + ")");
                                sf = sf.GetNextSubFeature() as IFeature;
                                sc++;
                            }
                        }
                        catch { }
                        extra = " id=" + fid + " type=" + ftype + " subs=[" + string.Join(",", subs) + "]";
                    }
                    else
                    {
                        extra = " FeatureByName=null";
                    }
                }
                catch (Exception ex) { extra = " err=" + ex.Message; }
            }
            Log("AddItemNotify", "etype=" + entityType + " name=" + (itemName ?? "") + extra);
        }
        catch { }
        return 0;
    }

    int OnDeletePre(int etype, string name) { try { Log("DeleteItemPreNotify", "etype=" + etype + " name=" + (name ?? "")); } catch { } return 0; }
    int OnDelete(int etype, string name) { try { Log("DeleteItemNotify", "etype=" + etype + " name=" + (name ?? "")); } catch { } return 0; }
    int OnPreRename(int etype, string oldName, string newName) { try { Log("PreRenameItemNotify", "etype=" + etype + " old=" + (oldName ?? "") + " new=" + (newName ?? "")); } catch { } return 0; }
    int OnRename(int etype, string oldName, string newName) { try { Log("RenameItemNotify", "etype=" + etype + " old=" + (oldName ?? "") + " new=" + (newName ?? "")); } catch { } return 0; }
    int OnAddDep(string path) { try { Log("AddDependencyNotify", "path=" + (path ?? "")); } catch { } return 0; }
    int OnDelDep(string path) { try { Log("DeleteDependencyNotify", "path=" + (path ?? "")); } catch { } return 0; }
    int OnDimChange(object displayDim) { try { Log("DimensionChangeNotify", DescribeObj(displayDim)); } catch { } return 0; }
    int OnAddCustProp(string p, string c, string v, int vt) { try { Log("AddCustomPropertyNotify", p + "=" + v + " cfg=" + c + " vt=" + vt); } catch { } return 0; }
    int OnChgCustProp(string p, string c, string ov, string nv, int vt) { try { Log("ChangeCustomPropertyNotify", p + ":" + ov + "->" + nv); } catch { } return 0; }
    int OnFmRebuild() { try { Log("FeatureManagerTreeRebuildNotify", ""); } catch { } return 0; }
    int OnRegen() { try { Log("RegenNotify", ""); } catch { } return 0; }
    int OnRegenPost() { try { Log("RegenPostNotify", ""); } catch { } return 0; }
    int OnRegenPost2(object stopFeat) { try { Log("RegenPostNotify2", DescribeObj(stopFeat)); } catch { } return 0; }
    int OnModify() { try { Log("ModifyNotify", ""); } catch { } return 0; }
    int OnSketchSolve(string featName) { try { Log("SketchSolveNotify", "name=" + (featName ?? "")); } catch { } return 0; }
    int OnBodyVis() { try { Log("BodyVisibleChangeNotify", ""); } catch { } return 0; }
    int OnCfgChange(string cfgName, object obj, int objType, int changeType)
    {
        try { Log("ConfigurationChangeNotify", "cfg=" + (cfgName ?? "") + " objType=" + objType + " changeType=" + changeType + " obj=" + DescribeObj(obj)); } catch { }
        return 0;
    }
    int OnSuppChange(Feature feat, int newState, int prevState, int cfgOpt, ref object cfgNames)
    {
        try { Log("SuppressionStateChangeNotify", DescribeObj(feat) + " " + prevState + "->" + newState); } catch { }
        return 0;
    }
    int OnUndoPre() { try { Log("UndoPreNotify", ""); } catch { } return 0; }
    int OnUndoPost() { try { Log("UndoPostNotify", ""); } catch { } return 0; }
    int OnDestroy2(int destroyType) { try { Log("DestroyNotify2", "type=" + destroyType); DetachCore(); } catch { } return 0; }

    void Subscribe(PartDoc p)
    {
        DPartDocEvents_Event ev = (DPartDocEvents_Event)p;
        ev.AddItemNotify += OnAddItem;
        ev.DeleteItemPreNotify += OnDeletePre;
        ev.DeleteItemNotify += OnDelete;
        ev.PreRenameItemNotify += OnPreRename;
        ev.RenameItemNotify += OnRename;
        ev.AddDependencyNotify += OnAddDep;
        ev.DeleteDependencyNotify += OnDelDep;
        ev.DimensionChangeNotify += OnDimChange;
        ev.AddCustomPropertyNotify += OnAddCustProp;
        ev.ChangeCustomPropertyNotify += OnChgCustProp;
        ev.FeatureManagerTreeRebuildNotify += OnFmRebuild;
        ev.RegenNotify += OnRegen;
        ev.RegenPostNotify += OnRegenPost;
        ev.RegenPostNotify2 += OnRegenPost2;
        ev.ModifyNotify += OnModify;
        ev.SketchSolveNotify += OnSketchSolve;
        ev.BodyVisibleChangeNotify += OnBodyVis;
        ev.ConfigurationChangeNotify += OnCfgChange;
        ev.SuppressionStateChangeNotify += OnSuppChange;
        ev.UndoPreNotify += OnUndoPre;
        ev.UndoPostNotify += OnUndoPost;
        ev.DestroyNotify2 += OnDestroy2;
    }

    void Unsubscribe(PartDoc p)
    {
        DPartDocEvents_Event ev = (DPartDocEvents_Event)p;
        ev.AddItemNotify -= OnAddItem;
        ev.DeleteItemPreNotify -= OnDeletePre;
        ev.DeleteItemNotify -= OnDelete;
        ev.PreRenameItemNotify -= OnPreRename;
        ev.RenameItemNotify -= OnRename;
        ev.AddDependencyNotify -= OnAddDep;
        ev.DeleteDependencyNotify -= OnDelDep;
        ev.DimensionChangeNotify -= OnDimChange;
        ev.AddCustomPropertyNotify -= OnAddCustProp;
        ev.ChangeCustomPropertyNotify -= OnChgCustProp;
        ev.FeatureManagerTreeRebuildNotify -= OnFmRebuild;
        ev.RegenNotify -= OnRegen;
        ev.RegenPostNotify -= OnRegenPost;
        ev.RegenPostNotify2 -= OnRegenPost2;
        ev.ModifyNotify -= OnModify;
        ev.SketchSolveNotify -= OnSketchSolve;
        ev.BodyVisibleChangeNotify -= OnBodyVis;
        ev.ConfigurationChangeNotify -= OnCfgChange;
        ev.SuppressionStateChangeNotify -= OnSuppChange;
        ev.UndoPreNotify -= OnUndoPre;
        ev.UndoPostNotify -= OnUndoPost;
        ev.DestroyNotify2 -= OnDestroy2;
    }

    string DetachCore()
    {
        if (attachedPart == null) return "ALREADY_DETACHED";
        string t = attachedTitle;
        try { Unsubscribe(attachedPart); } catch { }
        attachedPart = null;
        attachedTitle = "";
        return "DETACHED " + t;
    }

    string AttachActiveCore()
    {
        try
        {
            DetachCore();
            IModelDoc2 md = (IModelDoc2)app.ActiveDoc;
            if (md == null) return "NO_ACTIVE_DOC";
            if (md.GetType() != 1) return "NOT_PART_DOC type=" + md.GetType();
            PartDoc p = (PartDoc)md;
            attachedTitle = md.GetTitle();
            Subscribe(p);
            attachedPart = p;
            lock (logLock) { events.Clear(); seq = 0; swTimer.Restart(); }
            return "ATTACHED tid=" + GetCurrentThreadId() + " title=" + attachedTitle;
        }
        catch (Exception ex) { return "ATTACH_FAIL " + ex.Message; }
    }

    string ClearCore() { lock (logLock) { events.Clear(); seq = 0; swTimer.Restart(); } return "CLEARED"; }
    string MarkCore(string label) { Log("MARK", label ?? ""); return "MARKED " + (label ?? ""); }

    string DumpCore()
    {
        StringBuilder sb = new StringBuilder();
        lock (logLock)
        {
            for (int i = 0; i < events.Count; i++)
            {
                if (i > 0) sb.Append('\n');
                sb.Append(events[i]);
            }
        }
        return sb.ToString();
    }

    string SaveCore(string path)
    {
        try { File.WriteAllText(path, DumpCore(), Encoding.UTF8); return "SAVED " + events.Count; }
        catch (Exception ex) { return "SAVE_FAIL " + ex.Message; }
    }

    string OnUi(Func<string> f)
    {
        try
        {
            if (ui == null || !ui.IsHandleCreated) return "NO_UI_THREAD";
            if (!ui.InvokeRequired) return f();
            IAsyncResult ar = ui.BeginInvoke(f);
            if (!ar.AsyncWaitHandle.WaitOne(15000)) return "TIMEOUT_waiting_for_SW_main_thread";
            return (string)ui.EndInvoke(ar);
        }
        catch (Exception ex) { return "UI_FAIL " + ex.Message; }
    }

    public string Ping() { return OnUi(() => "pong6 tid=" + GetCurrentThreadId() + " attached=" + attachedTitle); }
    public string AttachActive() { return OnUi(() => AttachActiveCore()); }
    public string Detach() { return OnUi(() => DetachCore()); }
    public string ClearEvents() { return OnUi(() => ClearCore()); }
    public string Mark(string label) { return OnUi(() => MarkCore(label)); }
    public string DumpEvents() { return OnUi(() => DumpCore()); }
    public string SaveEvents(string path) { return OnUi(() => SaveCore(path)); }
}
