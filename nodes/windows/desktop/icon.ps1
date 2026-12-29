# Generate the multi-size application icon entirely from the source tree.
param([string]$Path)
Add-Type -AssemblyName System.Drawing
$sizes=@(16,24,32,48,64,128,256)
$writer=[IO.BinaryWriter]::new([IO.File]::Create($Path))
try {
    $writer.Write([uint16]0)
    $writer.Write([uint16]1)
    $writer.Write([uint16]$sizes.Length)
    $frames=@()
    $offset=6+16*$sizes.Length
    foreach($size in $sizes) {
        $bitmap=[Drawing.Bitmap]::new($size,$size)
        $g=[Drawing.Graphics]::FromImage($bitmap)
        $mem=[IO.MemoryStream]::new()
        $pen=[Drawing.Pen]::new([Drawing.Color]::White,5)
        try {
            $g.SmoothingMode='AntiAlias'
            $g.ScaleTransform($size/64.0,$size/64.0)
            $g.FillEllipse([Drawing.Brushes]::RoyalBlue,0,0,64,64)
            $g.DrawPolygon($pen,[Drawing.Point[]]@([Drawing.Point]::new(32,15),
                [Drawing.Point]::new(16,42),[Drawing.Point]::new(48,42)))
            $g.FillEllipse([Drawing.Brushes]::Aquamarine,24,7,16,16)
            $g.FillEllipse([Drawing.Brushes]::White,9,35,14,14)
            $g.FillEllipse([Drawing.Brushes]::White,41,35,14,14)
            $bitmap.Save($mem,[Drawing.Imaging.ImageFormat]::Png)
            $frames+=,($mem.ToArray())
            $writer.Write([byte]($size%256))
            $writer.Write([byte]($size%256))
            $writer.Write([uint16]0)
            $writer.Write([uint16]1)
            $writer.Write([uint16]32)
            $writer.Write([uint32]$mem.Length)
            $writer.Write([uint32]$offset)
            $offset+=$mem.Length
        } finally {$mem.Dispose();$pen.Dispose();$g.Dispose();$bitmap.Dispose()}
    }
    foreach($frame in $frames) {$writer.Write([byte[]]$frame)}
} finally {$writer.Dispose()}
