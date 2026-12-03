# Extract plaintext link meshes and CAD mass properties from a SolidWorks assembly.
# usage: powershell -File extract_cad.ps1 -Config <config.json>
#
# Inputs : <work_dir>/groups.json (from make_groups.py), optional <work_dir>/extras.json
# Outputs: <work_dir>/meshes/<link>.STL          mesh in the link coordinate system
#          <work_dir>/evidence/extra_<part>.STL  extra part in the assembly frame
#          <work_dir>/evidence/sw_extract.json   mass properties, frames, mesh metadata
#
# Notes that matter:
#  * mass properties are selection based (Select4) - setting IMassProperty2.SelectedItems can
#    throw RPC_E_SERVERFAULT on some SolidWorks versions;
#  * mirrored sub-assembly instances have a negative determinant transform: winding is flipped
#    so that normals stay outward;
#  * GetMomentOfInertia(0) returns products of inertia (+int xy dm); the URDF conversion is done
#    in build_urdf.py (negate off-diagonals).
param([Parameter(Mandatory = $true)][string]$Config)
$ErrorActionPreference = 'Stop'
$cfg = Get-Content -LiteralPath $Config -Encoding UTF8 -Raw | ConvertFrom-Json
$lib = $cfg.solidworks.interop
if (-not (Test-Path -LiteralPath $lib)) { throw "interop assembly not found: $lib" }
$work = $cfg.work_dir
$meshDir = Join-Path $work 'meshes'
$evDir = Join-Path $work 'evidence'
New-Item -ItemType Directory -Force -Path $meshDir, $evDir | Out-Null
$groupsJson = Join-Path $work 'groups.json'
$extrasJson = Join-Path $work 'extras.json'
if (-not (Test-Path -LiteralPath $groupsJson)) { throw "missing $groupsJson - run make_groups.py first" }

Add-Type -Path $lib
Add-Type -ReferencedAssemblies $lib -TypeDefinition @'
using System;
using System.IO;
using System.Text;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;

public static class CadExport {
 public static ISldWorks sw;
 public static IModelDoc2 doc;
 static Dictionary<string,IComponent2> comps = new Dictionary<string,IComponent2>(StringComparer.Ordinal);
 static Dictionary<string,float[]> cache = new Dictionary<string,float[]>(StringComparer.Ordinal);

 public static object Open(string path, string progid){
  Type t = Type.GetTypeFromProgID(progid, true);
  sw = (ISldWorks)Activator.CreateInstance(t);
  sw.Visible = true;
  var spec = (IDocumentSpecification)sw.GetOpenDocSpec(path);
  spec.ReadOnly = true; spec.Silent = true; spec.LightWeight = false;
  spec.UseSpeedPak = false; spec.UseLightWeightDefault = false;
  doc = (IModelDoc2)sw.OpenDoc7(spec);
  if (doc == null) throw new Exception("OpenDoc7 failed err=" + spec.Error + " warn=" + spec.Warning);
  comps.Clear();
  object[] all = (object[])((IAssemblyDoc)doc).GetComponents(false);
  if (all == null) throw new Exception("no components");
  foreach (object o in all) {
   IComponent2 c = (IComponent2)o;
   if (!comps.ContainsKey(c.Name2)) comps.Add(c.Name2, c);
  }
  return new Dictionary<string,object>{
   {"Revision", sw.RevisionNumber()}, {"Path", doc.GetPathName()},
   {"Configuration", doc.ConfigurationManager.ActiveConfiguration.Name},
   {"ReadOnly", doc.IsOpenedReadOnly()}, {"ComponentCount", comps.Count}};
 }

 public static string[] AllNames(){
  List<string> a = new List<string>(comps.Keys); a.Sort(StringComparer.Ordinal); return a.ToArray();
 }

 static IComponent2 Get(string link, string n){
  if (!comps.ContainsKey(n)) throw new Exception(link + ": missing component " + n);
  IComponent2 c = comps[n];
  if (c.IsSuppressed()) throw new Exception(link + ": suppressed " + n);
  IModelDoc2 pd = (IModelDoc2)c.GetModelDoc2();
  if (!(pd is IPartDoc)) throw new Exception(link + ": not a resolved part " + n);
  return c;
 }

 static double[] Xf(IComponent2 c, IMathTransform csT){
  if (csT == null) return (double[])c.Transform2.ArrayData;
  return (double[])((IMathTransform)c.Transform2.Multiply(csT.Inverse())).ArrayData;
 }
 static double Det(double[] t){
  double s = t[12];
  double m00=t[0]*s, m01=t[3]*s, m02=t[6]*s;
  double m10=t[1]*s, m11=t[4]*s, m12=t[7]*s;
  double m20=t[2]*s, m21=t[5]*s, m22=t[8]*s;
  return m00*(m11*m22-m12*m21) - m01*(m10*m22-m12*m20) + m02*(m10*m21-m11*m20);
 }
 static double[] Pt(double x, double y, double z, double[] t){
  double s = t[12];
  return new double[]{
   s*(x*t[0]+y*t[3]+z*t[6]) + t[9],
   s*(x*t[1]+y*t[4]+z*t[7]) + t[10],
   s*(x*t[2]+y*t[5]+z*t[8]) + t[11]};
 }

 public static object Props(string link, string[] names, string cs){
  IMathTransform csT = null;
  if (cs != null && cs.Length > 0) {
   csT = (IMathTransform)doc.Extension.GetCoordinateSystemTransformByName(cs);
   if (csT == null) throw new Exception(link + ": missing coordinate system " + cs);
  }
  var audit = new List<object>();
  doc.ClearSelection2(true);
  foreach (string n in names) {
   IComponent2 c = Get(link, n);
   if (!c.Select4(true, null, false)) throw new Exception(link + ": Select4 failed " + n);
   object info; object[] bodies = (object[])c.GetBodies3(0, out info);
   audit.Add(new Dictionary<string,object>{
    {"Name", n}, {"Path", ((IModelDoc2)c.GetModelDoc2()).GetPathName()},
    {"Bodies", bodies == null ? 0 : bodies.Length}, {"Hidden", c.IsHidden(false)}});
  }
  IMassProperty2 mp = (IMassProperty2)doc.Extension.CreateMassProperty2();
  mp.UseSystemUnits = true;
  mp.IncludeHiddenBodiesOrComponents = true;
  bool coordOk = csT == null ? false : mp.SetCoordinateSystem((MathTransform)csT);
  bool ok = mp.Recalculate();
  var result = new Dictionary<string,object>{
   {"Link", link}, {"CoordinateSystem", cs}, {"CoordinateSystemOk", coordOk}, {"Recalculated", ok},
   {"MassKg", mp.Mass}, {"VolumeM3", mp.Volume}, {"COM", (double[])mp.CenterOfMass},
   {"Inertia", (double[])mp.GetMomentOfInertia(0)}, {"Components", audit}};
  doc.ClearSelection2(true);
  return result;
 }

 public static object Mesh(string link, string[] names, string cs, string output){
  IMathTransform csT = null;
  if (cs != null && cs.Length > 0) {
   csT = (IMathTransform)doc.Extension.GetCoordinateSystemTransformByName(cs);
   if (csT == null) throw new Exception(link + ": missing coordinate system " + cs);
  }
  var tris = new List<double[]>();
  var audit = new List<object>();
  int flipped = 0;
  foreach (string n in names) {
   IComponent2 c = Get(link, n);
   IPartDoc part = (IPartDoc)c.GetModelDoc2();
   string key = ((IModelDoc2)part).GetPathName() + "|" + c.ReferencedConfiguration;
   float[] tri;
   if (!cache.TryGetValue(key, out tri)) {
    tri = (float[])part.GetTessTriangles(true);
    if (tri == null || tri.Length == 0 || tri.Length % 9 != 0) throw new Exception(link + ": no tessellation " + n);
    cache[key] = tri;
   }
   double[] t = Xf(c, csT);
   double det = Det(t);
   for (int i = 0; i < tri.Length; i += 9) {
    double[] a = Pt((double)tri[i],   (double)tri[i+1], (double)tri[i+2], t);
    double[] b = Pt((double)tri[i+3], (double)tri[i+4], (double)tri[i+5], t);
    double[] d = Pt((double)tri[i+6], (double)tri[i+7], (double)tri[i+8], t);
    if (det < 0) { double[] tmp = b; b = d; d = tmp; flipped++; }
    tris.Add(a); tris.Add(b); tris.Add(d);
   }
   audit.Add(new Dictionary<string,object>{{"Name", n}, {"Triangles", tri.Length/9}, {"Det", det}});
  }
  return WriteStl(link, cs, output, tris, flipped, audit);
 }

 static object WriteStl(string link, string cs, string output, List<double[]> tris, int flipped, List<object> audit){
  double[] lo = {double.MaxValue, double.MaxValue, double.MaxValue};
  double[] hi = {double.MinValue, double.MinValue, double.MinValue};
  int count = tris.Count / 3;
  using (BinaryWriter bw = new BinaryWriter(File.Create(output))) {
   byte[] head = new byte[80];
   byte[] text = Encoding.ASCII.GetBytes("CAD tessellation; " + link + "; frame=" + (cs==null||cs.Length==0?"ASSEMBLY":cs) + "; SI meters");
   Array.Copy(text, head, Math.Min(text.Length, 80));
   bw.Write(head); bw.Write((uint)count);
   for (int i = 0; i < tris.Count; i += 3) {
    double[] a = tris[i], b = tris[i+1], c2 = tris[i+2];
    double ux=b[0]-a[0], uy=b[1]-a[1], uz=b[2]-a[2];
    double vx=c2[0]-a[0], vy=c2[1]-a[1], vz=c2[2]-a[2];
    double nx=uy*vz-uz*vy, ny=uz*vx-ux*vz, nz=ux*vy-uy*vx;
    double len = Math.Sqrt(nx*nx+ny*ny+nz*nz);
    if (len > 0) { nx/=len; ny/=len; nz/=len; }
    bw.Write((float)nx); bw.Write((float)ny); bw.Write((float)nz);
    for (int j = 0; j < 3; j++) {
     double[] v = tris[i+j];
     for (int k = 0; k < 3; k++) {
      if (double.IsNaN(v[k]) || double.IsInfinity(v[k])) throw new Exception(link + ": nonfinite vertex");
      if (v[k] < lo[k]) lo[k] = v[k];
      if (v[k] > hi[k]) hi[k] = v[k];
      bw.Write((float)v[k]);
     }
    }
    bw.Write((ushort)0);
   }
  }
  return new Dictionary<string,object>{
   {"Link", link}, {"CoordinateSystem", cs}, {"File", Path.GetFileName(output)},
   {"Triangles", count}, {"FlippedTriangles", flipped}, {"BoundsMin", lo}, {"BoundsMax", hi},
   {"SizeBytes", (new FileInfo(output)).Length}, {"Sha256", Sha(output)}, {"Components", audit}};
 }

 public static string Sha(string path){
  using (var sha = System.Security.Cryptography.SHA256.Create())
  using (FileStream fs = File.OpenRead(path)) {
   byte[] h = sha.ComputeHash(fs);
   var sb = new StringBuilder();
   foreach (byte b in h) sb.Append(b.ToString("x2"));
   return sb.ToString();
  }
 }

 public static object AllFrames(){
  var list = new List<object>();
  IFeature f = (IFeature)doc.FirstFeature();
  while (f != null) {
   if (f.GetTypeName2() == "CoordSys") {
    object tr = doc.Extension.GetCoordinateSystemTransformByName(f.Name);
    if (tr != null) list.Add(new Dictionary<string,object>{{"Name", f.Name}, {"Array", (double[])((IMathTransform)tr).ArrayData}});
   }
   f = (IFeature)f.GetNextFeature();
  }
  return list;
 }

 public static void Close(){
  try { if (doc != null) sw.CloseDoc(doc.GetTitle()); } catch (Exception) {}
  try { sw.ExitApp(); } catch (Exception) {}
 }
}
'@

$groups = Get-Content -LiteralPath $groupsJson -Encoding UTF8 -Raw | ConvertFrom-Json
$extras = @()
if (Test-Path -LiteralPath $extrasJson) {
    # NOTE: ConvertFrom-Json returns a JSON array as one object in PowerShell 5.1, so flatten it.
    $parsed = Get-Content -LiteralPath $extrasJson -Encoding UTF8 -Raw | ConvertFrom-Json
    $mapped = @($cfg.extras.PSObject.Properties.Name)
    $extras = @()
    foreach ($e in $parsed) { if ($mapped -contains [string]$e) { $extras += [string]$e } }
}
$info = [CadExport]::Open($cfg.assembly, $cfg.solidworks.progid)
$names = [CadExport]::AllNames()
$result = [ordered]@{ Open = $info; AllNames = $names; Links = @(); Meshes = @(); Extras = @(); ExtraMeshes = @(); Frames = @(); Errors = @() }
$info | ConvertTo-Json -Compress
$fail = @()
try {
    foreach ($g in $groups) {
        $grp = $null; $mesh = $null
        try { $grp = [CadExport]::Props($g.link, [string[]]$g.names, $g.cs) }
        catch { $fail += ($g.link + ' PROPS: ' + $_.Exception.Message); Write-Output ('PROPSFAIL ' + $g.link + ' ' + $_.Exception.Message) }
        try {
            $mesh = [CadExport]::Mesh($g.link, [string[]]$g.names, $g.cs, (Join-Path $meshDir ($g.link + '.STL')))
        }
        catch { $fail += ($g.link + ' MESH: ' + $_.Exception.Message); Write-Output ('MESHFAIL ' + $g.link + ' ' + $_.Exception.Message) }
        if ($grp -ne $null) { $result.Links += , $grp }
        if ($mesh -ne $null) { $result.Meshes += , $mesh }
        if ($grp -ne $null -and $mesh -ne $null) {
            Write-Output ("OK  {0,-24} mass={1,8:N5} tris={2,7} flipped={3,5}" -f $g.link, $grp.MassKg, $mesh.Triangles, $mesh.FlippedTriangles)
        }
    }
    Write-Output ("--- extras: " + $extras.Count)
    foreach ($n in $extras) {
        try {
            $safe = ([string]$n -replace '[\\/:*?"<>|]', '_')
            $p = [CadExport]::Props('EXTRA', [string[]]@($n), '')
            $m = [CadExport]::Mesh('EXTRA', [string[]]@($n), '', (Join-Path $evDir ('extra_' + $safe + '.STL')))
            $p['File'] = $m['File']
            $result.Extras += , $p
            $result.ExtraMeshes += , $m
            Write-Output ("EX  {0,-56} mass={1,8:N5} tris={2,7}" -f [string]$n, $p.MassKg, $m.Triangles)
        }
        catch {
            $fail += ('EXTRA ' + [string]$n + ': ' + $_.Exception.Message)
            Write-Output ("EXFAIL " + [string]$n + ' ' + $_.Exception.Message)
        }
    }
    $result.Frames = [CadExport]::AllFrames()
}
finally {
    $result.Errors = $fail
    $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $evDir 'sw_extract.json') -Encoding utf8
    [CadExport]::Close()
}
Write-Output ('FAILURES: ' + $fail.Count)
if ($fail.Count -gt 0) { exit 1 }
