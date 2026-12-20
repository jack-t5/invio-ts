"""Disegna l'icona dell'app (assets/icona.png 1024x1024 e assets/InvioTS.icns). Solo macOS (Quartz + iconutil).
Uso: python tools/crea_icona.py"""
import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import Quartz as Q

ASSETS = Path(__file__).resolve().parent.parent / "assets"
S = 1024


def rgb(h, a=1.0):
    return Q.CGColorCreateGenericRGB(int(h[0:2], 16) / 255, int(h[2:4], 16) / 255, int(h[4:6], 16) / 255, a)


def rett_arrotondato(ctx, x, y, w, h, r):
    p = Q.CGPathCreateWithRoundedRect(Q.CGRectMake(x, y, w, h), r, r, None)
    Q.CGContextAddPath(ctx, p)


def disegna(percorso: Path):
    cs = Q.CGColorSpaceCreateDeviceRGB()
    ctx = Q.CGBitmapContextCreate(None, S, S, 8, 0, cs, Q.kCGImageAlphaPremultipliedLast)
    # sfondo: quadrato arrotondato stile macOS con sfumatura blu
    m = 100
    Q.CGContextSaveGState(ctx)
    rett_arrotondato(ctx, m, m, S - 2 * m, S - 2 * m, 185)
    Q.CGContextClip(ctx)
    grad = Q.CGGradientCreateWithColors(cs, [rgb("3A8DDE"), rgb("1F4E9C")], [0.0, 1.0])
    Q.CGContextDrawLinearGradient(ctx, grad, Q.CGPointMake(0, S - m), Q.CGPointMake(0, m), 0)
    Q.CGContextRestoreGState(ctx)
    # documento bianco con angolo piegato
    x0, y0, w, h, piega = 300, 230, 400, 540, 110
    Q.CGContextSetShadowWithColor(ctx, Q.CGSizeMake(0, -14), 30, rgb("000000", 0.28))
    Q.CGContextSetFillColorWithColor(ctx, rgb("FFFFFF"))
    Q.CGContextMoveToPoint(ctx, x0, y0)
    Q.CGContextAddLineToPoint(ctx, x0 + w, y0)
    Q.CGContextAddLineToPoint(ctx, x0 + w, y0 + h - piega)
    Q.CGContextAddLineToPoint(ctx, x0 + w - piega, y0 + h)
    Q.CGContextAddLineToPoint(ctx, x0, y0 + h)
    Q.CGContextClosePath(ctx)
    Q.CGContextFillPath(ctx)
    Q.CGContextSetShadowWithColor(ctx, Q.CGSizeMake(0, 0), 0, None)
    Q.CGContextSetFillColorWithColor(ctx, rgb("C9DAF2"))
    Q.CGContextMoveToPoint(ctx, x0 + w - piega, y0 + h)
    Q.CGContextAddLineToPoint(ctx, x0 + w - piega, y0 + h - piega)
    Q.CGContextAddLineToPoint(ctx, x0 + w, y0 + h - piega)
    Q.CGContextClosePath(ctx)
    Q.CGContextFillPath(ctx)
    # croce sanitaria e righe di testo
    Q.CGContextSetFillColorWithColor(ctx, rgb("2F6FC4"))
    cx, cy, b, l = x0 + 95, y0 + h - 115, 26, 90
    Q.CGContextFillRect(ctx, Q.CGRectMake(cx - b, cy - l / 2, 2 * b, l))
    Q.CGContextFillRect(ctx, Q.CGRectMake(cx - l / 2, cy - b, l, 2 * b))
    Q.CGContextSetFillColorWithColor(ctx, rgb("B7C7DE"))
    for i, lung in enumerate((300, 300, 240, 300, 180)):
        rett_arrotondato(ctx, x0 + 50, y0 + 300 - i * 52, lung, 22, 11)
        Q.CGContextFillPath(ctx)
    # distintivo verde con freccia di invio
    bx, by, r = 690, 300, 135
    Q.CGContextSetShadowWithColor(ctx, Q.CGSizeMake(0, -8), 22, rgb("000000", 0.3))
    Q.CGContextSetFillColorWithColor(ctx, rgb("2DB36B"))
    Q.CGContextAddEllipseInRect(ctx, Q.CGRectMake(bx - r, by - r, 2 * r, 2 * r))
    Q.CGContextFillPath(ctx)
    Q.CGContextSetShadowWithColor(ctx, Q.CGSizeMake(0, 0), 0, None)
    Q.CGContextSetFillColorWithColor(ctx, rgb("FFFFFF"))
    Q.CGContextFillRect(ctx, Q.CGRectMake(bx - 20, by - 70, 40, 85))
    Q.CGContextMoveToPoint(ctx, bx - 70, by + 5)
    Q.CGContextAddLineToPoint(ctx, bx + 70, by + 5)
    Q.CGContextAddLineToPoint(ctx, bx, by + 80)
    Q.CGContextClosePath(ctx)
    Q.CGContextFillPath(ctx)

    img = Q.CGBitmapContextCreateImage(ctx)
    url = Q.CFURLCreateWithFileSystemPath(None, str(percorso), Q.kCFURLPOSIXPathStyle, False)
    dest = Q.CGImageDestinationCreateWithURL(url, "public.png", 1, None)
    Q.CGImageDestinationAddImage(dest, img, None)
    if not Q.CGImageDestinationFinalize(dest):
        raise SystemExit("PNG non scritto")


def main():
    ASSETS.mkdir(exist_ok=True)
    png = ASSETS / "icona.png"
    disegna(png)
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "InvioTS.iconset"
        iconset.mkdir()
        for lato in (16, 32, 128, 256, 512):
            for scala in (1, 2):
                nome = f"icon_{lato}x{lato}{'@2x' if scala == 2 else ''}.png"
                subprocess.run(["sips", "-z", str(lato * scala), str(lato * scala), str(png), "--out", str(iconset / nome)],
                               check=True, capture_output=True)
        subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ASSETS / "InvioTS.icns")], check=True)
    print("Creati assets/icona.png e assets/InvioTS.icns")


if __name__ == "__main__":
    main()
