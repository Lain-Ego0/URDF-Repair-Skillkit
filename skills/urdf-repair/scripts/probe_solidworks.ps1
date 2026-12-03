# Inventory a SolidWorks assembly: components (with state) and assembly coordinate systems.
# usage: powershell -File probe_solidworks.ps1 -Config <config.json>
# Writes <work_dir>/probe.json . Never modifies the assembly (read-only, silent, fully resolved).
param(
    [Parameter(Mandatory = $true)][string]$Config
)
$ErrorActionPreference = 'Stop'
$cfg = Get-Content -LiteralPath $Config -Encoding UTF8 -Raw | ConvertFrom-Json
$lib = $cfg.solidworks.interop
if (-not (Test-Path -LiteralPath $lib)) { throw "interop assembly not found: $lib" }
$work = $cfg.work_dir
New-Item -ItemType Directory -Force -Path $work | Out-Null
$out = Join-Path $work 'probe.json'

Add-Type -Path $lib
Add-Type -ReferencedAssemblies $lib -TypeDefinition @'
using System;
using System.Collections.Generic;
using SolidWorks.Interop.sldworks;
public static class SwProbe {
 public static ISldWorks sw; public static IModelDoc2 doc;
 public static object Open(string path, string progid){
  Type t = Type.GetTypeFromProgID(progid, true);
  sw = (ISldWorks)Activator.CreateInstance(t);
  sw.Visible = true;                       // some APIs return null on an invisible document
  var spec = (IDocumentSpecification)sw.GetOpenDocSpec(path);
  spec.ReadOnly = true; spec.Silent = true; spec.LightWeight = false;
  spec.UseSpeedPak = false; spec.UseLightWeightDefault = false;
  doc = (IModelDoc2)sw.OpenDoc7(spec);
  if (doc == null) throw new Exception("OpenDoc7 failed err=" + spec.Error + " warn=" + spec.Warning);
  var comps = new List<object>();
  foreach (object o in (object[])((IAssemblyDoc)doc).GetComponents(false)) {
   IComponent2 c = (IComponent2)o;
   IModelDoc2 pd = (IModelDoc2)c.GetModelDoc2();
   comps.Add(new Dictionary<string,object>{
    {"Name", c.Name2},
    {"Part", pd == null ? "" : pd.GetPathName()},
    {"Suppressed", c.IsSuppressed()},
    {"Hidden", c.IsHidden(false)},
    {"Config", c.ReferencedConfiguration}});
  }
  var frames = new List<object>();
  IFeature f = (IFeature)doc.FirstFeature();
  while (f != null) {
   if (f.GetTypeName2() == "CoordSys") {
    object tr = doc.Extension.GetCoordinateSystemTransformByName(f.Name);
    if (tr != null) frames.Add(new Dictionary<string,object>{
      {"Name", f.Name}, {"Array", (double[])((IMathTransform)tr).ArrayData}});
   }
   f = (IFeature)f.GetNextFeature();
  }
  return new Dictionary<string,object>{
   {"Revision", sw.RevisionNumber()},
   {"Path", doc.GetPathName()},
   {"Configuration", doc.ConfigurationManager.ActiveConfiguration.Name},
   {"Components", comps},
   {"Frames", frames}};
 }
 public static void Close(){
  try { if (doc != null) sw.CloseDoc(doc.GetTitle()); } catch (Exception) {}
  try { sw.ExitApp(); } catch (Exception) {}
 }
}
'@
try {
    $result = [SwProbe]::Open($cfg.assembly, $cfg.solidworks.progid)
    $result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath $out -Encoding utf8
    Write-Output ("components=" + $result.Components.Count + " coordinate_systems=" + $result.Frames.Count)
    Write-Output ("written " + $out)
}
finally {
    [SwProbe]::Close()
}
