param(
    [Parameter(Mandatory = $true)][string]$Manifest,
    [Parameter(Mandatory = $true)][string]$OutDir
)

$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8
Add-Type -AssemblyName System.Drawing

if (-not ('IconExtract' -as [type])) {
Add-Type -TypeDefinition @'
using System;
using System.Drawing;
using System.Runtime.InteropServices;

public static class IconExtract
{
    [StructLayout(LayoutKind.Sequential, CharSet = CharSet.Unicode)]
    public struct SHFILEINFO
    {
        public IntPtr hIcon;
        public int iIcon;
        public uint dwAttributes;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 260)] public string szDisplayName;
        [MarshalAs(UnmanagedType.ByValTStr, SizeConst = 80)] public string szTypeName;
    }

    [ComImport, Guid("46EB5926-582E-4017-9FDF-E8998DAA0950"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    public interface IImageList
    {
        [PreserveSig] int Add(IntPtr hbmImage, IntPtr hbmMask);
        [PreserveSig] int ReplaceIcon(int i, IntPtr hicon);
        [PreserveSig] int SetOverlayImage(int iImage, int iOverlay);
        [PreserveSig] int Replace(int i, IntPtr hbmImage, IntPtr hbmMask);
        [PreserveSig] int AddMasked(IntPtr hbmImage, int crMask);
        [PreserveSig] int Draw(IntPtr hdc, int i, int x, int y);
        [PreserveSig] int Remove(int i);
        [PreserveSig] int GetIcon(int i, int flags, out IntPtr picon);
    }

    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    private static extern IntPtr SHGetFileInfo(string pszPath, uint dwFileAttributes,
        out SHFILEINFO psfi, uint cbFileInfo, uint uFlags);

    [DllImport("comctl32.dll")]
    private static extern int SHGetImageList(int iImageList, ref Guid riid, out IImageList ppv);

    const uint SHGFI_SYSICONINDEX = 0x4000;
    const uint SHGFI_USEFILEATTRIBUTES = 0x10;
    const int SHIL_JUMBO = 0x4;

    public static bool Save(string path, string outFile, int minSize)
    {
        try
        {
            SHFILEINFO sfi = new SHFILEINFO();
            IntPtr hr = SHGetFileInfo(path, 0, out sfi, (uint)Marshal.SizeOf(sfi), SHGFI_SYSICONINDEX);
            if (hr == IntPtr.Zero) return false;

            IImageList list;
            Guid iid = new Guid("46EB5926-582E-4017-9FDF-E8998DAA0950");
            if (SHGetImageList(SHIL_JUMBO, ref iid, out list) != 0 || list == null) return false;

            IntPtr hIcon;
            if (list.GetIcon(sfi.iIcon, 0x1, out hIcon) != 0 || hIcon == IntPtr.Zero) return false;

            using (Icon icon = Icon.FromHandle(hIcon))
            using (Bitmap bmp = icon.ToBitmap())
            {
                if (bmp.Width < minSize || bmp.Height < minSize) return false;
                bmp.Save(outFile, System.Drawing.Imaging.ImageFormat.Png);
            }
            return true;
        }
        catch { return false; }
    }
}
'@
}

$items = Get-Content -LiteralPath $Manifest -Raw -Encoding UTF8 | ConvertFrom-Json
$ok = 0
$fail = 0

foreach ($it in $items) {
    $out = Join-Path $OutDir ($it.id + '.png')
    if (Test-Path -LiteralPath $out) { $ok++; continue }
    $src = $it.src
    if (-not $src -or -not (Test-Path -LiteralPath $src)) { $fail++; continue }

    $done = $false

    # 1) jumbo icon list (256px) for exe/dll
    if ($src -match '\.(exe|dll|ico)$') { $done = [IconExtract]::Save($src, $out, 64) }

    # 2) plain .ico file
    if (-not $done -and $src -match '\.ico$') {
        try {
            $icon = New-Object System.Drawing.Icon($src)
            $bmp = $icon.ToBitmap()
            $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
            $icon.Dispose(); $bmp.Dispose(); $done = $true
        } catch { }
    }

    # 3) associated icon (32px)
    if (-not $done) {
        try {
            $icon = [System.Drawing.Icon]::ExtractAssociatedIcon($src)
            if ($icon) {
                $bmp = $icon.ToBitmap()
                $bmp.Save($out, [System.Drawing.Imaging.ImageFormat]::Png)
                $icon.Dispose(); $bmp.Dispose(); $done = $true
            }
        } catch { }
    }

    if ($done) { $ok++ } else { $fail++ }
}

[Console]::Out.Write(([pscustomobject]@{ ok = $ok; fail = $fail } | ConvertTo-Json -Compress))
