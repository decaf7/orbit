"""The substance of her arms and hands: one soft solid body, drawn by the graphics chip.

Everything is a chain of round cones (a finger bone, a piece of arm). They melt into each other where they belong together, and
into the orb itself where an arm leaves her, so nothing is stuck on. It is the stuff of the orb: dark glass, with the same bright
lines going round it, in the same colours at the same height."""

from __future__ import annotations

import struct
import sys

import objc
import Quartz as Q

MOST = 72
CODE = """
#include <metal_stdlib>
using namespace metal;
struct Cone { float4 a; float4 b; float4 k; };                 // xyz and radius, twice; k: hand, part (0 arm, 1 palm, 2.. fingers, 20 wood, 21 metal, 22 paint), where along the limb it begins and ends
struct World { float4 box; float4 size; float4 top; float4 mid; float4 low; float4 more; float4 arm[2]; };
struct V { float4 at [[position]]; };
vertex V all(uint i [[vertex_id]]) { V v; v.at = float4(i == 1 ? 3 : -1, i == 2 ? 3 : -1, 0, 1); return v; }

static float cone(float3 p, float3 a, float3 b, float r1, float r2) {
    float3 ba = b - a; float l2 = max(dot(ba, ba), 1e-6), rr = r1 - r2, a2 = l2 - rr * rr, il2 = 1.0 / l2;
    float3 pa = p - a; float y = dot(pa, ba), z = y - l2; float3 q = pa * l2 - ba * y; float x2 = dot(q, q), y2 = y * y * l2, z2 = z * z * l2;
    float k = sign(rr) * rr * rr * x2;
    if (sign(z) * a2 * z2 > k) return sqrt(x2 + z2) * il2 - r2;
    if (sign(y) * a2 * y2 < k) return sqrt(x2 + y2) * il2 - r1;
    return (sqrt(x2 * a2 * il2) + y * rr) * il2 - r1;
}
static float melt(float a, float b, float k) { float h = max(k - abs(a - b), 0.0) / k; return min(a, b) - h * h * h * k / 6.0; }

static float2 lane(float3 p, constant Cone *c, thread const uchar *L, int n) {          // how far along the limb a place on it is, counted from her side
    float sum = 0, all = 1e-9, hand = 0;
    for (int j = 0; j < n; j++) {
        int i = L[j]; if (c[i].k.y >= 20) continue;
        float3 a = c[i].a.xyz, ba = c[i].b.xyz - a; float t = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
        float d = length(p - a - ba * t) - mix(c[i].a.w, c[i].b.w, t), g = exp(-max(d, -0.02) * 60.0);
        sum += g * mix(c[i].k.z, c[i].k.w, t); all += g; hand += g * (c[i].k.y > 0.5 ? 1.0 : 0.0);
    }
    return float2(sum, hand) / all;
}
struct Hit { float d; float own; float tool; int what; };                            // own: how far this is from being the orb itself
static Hit body(float3 p, constant Cone *c, thread const uchar *L, int n, constant World &w) {
    float arm[2] = {9, 9}, palm[2] = {9, 9}, tips[2] = {9, 9}, last = 9, tool = 9; int was = -1, what = 0;
    for (int j = 0; j < n; j++) {
        int i = L[j]; float d = cone(p, c[i].a.xyz, c[i].b.xyz, c[i].a.w, c[i].b.w);
        int h = int(c[i].k.x), part = int(c[i].k.y);
        if (part >= 20) { if (d < tool) { tool = d; what = part; } }
        else if (part == 0) arm[h] = min(arm[h], d);
        else if (part == 1) palm[h] = melt(palm[h], d, 0.09);
        else {
            int id = h * 16 + part;
            if (id != was) { if (was >= 0) tips[was / 16] = melt(tips[was / 16], last, 0.018); last = d; was = id; }
            else last = melt(last, d, 0.022);
        }
    }
    if (was >= 0) tips[was / 16] = melt(tips[was / 16], last, 0.018);
    float all = 9, orb = length(p) - 0.93;
    for (int h = 0; h < 2; h++) all = min(all, melt(melt(palm[h], tips[h], 0.075), min(arm[h], 8.0) > 7 ? 9.0 : melt(arm[h], orb, 0.42), 0.12));
    Hit o; o.d = min(all, tool); o.tool = tool - all; o.what = what;
    float hands = min(min(palm[0], palm[1]), min(tips[0], tips[1]));
    o.own = max(smoothstep(0.0, 0.17, orb), smoothstep(0.05, 0.0, min(hands, tool)));     // before her face a hand is a hand
    return o;
}

fragment float4 flesh(V v [[stage_in]], constant Cone *c [[buffer(0)]], constant World &w [[buffer(1)]]) {
    int n = int(w.size.z); float px = w.size.w;                 // one pixel, in radii
    float2 p = w.box.xy + v.at.xy * px;
    if ((any(p < w.arm[0].xy) || any(p > w.arm[0].zw)) && (any(p < w.arm[1].xy) || any(p > w.arm[1].zw))) return float4(0);
    float flat = 9, zt = -9; uchar L[72]; int m = 0;             // L: the parts near this pixel. The ray goes straight in, so it never meets the others
    for (int i = 0; i < n; i++) {
        float2 a = c[i].a.xy, ba = c[i].b.xy - a; float t = clamp(dot(p - a, ba) / max(dot(ba, ba), 1e-6), 0.0, 1.0);
        float r = mix(c[i].a.w, c[i].b.w, t); flat = min(flat, length(p - a - ba * t) - r); zt = max(zt, mix(c[i].a.z, c[i].b.z, t) + r);
        if (length(p - a - ba * t) - max(c[i].a.w, c[i].b.w) < (c[i].k.y == 0 ? 0.48 : 0.26)) L[m++] = uchar(i);
    }
    if (flat > 0.34) return float4(0);
    float shade = 0.30 * exp(-max(flat, 0.0) * 13.0) * smoothstep(0.95, 1.12, length(p));
    if (flat > 0.16) return float4(0, 0, 0, shade * smoothstep(0.34, 0.16, flat));
    float z = zt + 0.12, best = 9, zbest = z; Hit h; bool hit = false;
    for (int i = 0; i < 44; i++) {
        h = body(float3(p, z), c, L, m, w);
        if (h.d < best) { best = h.d; zbest = z; }
        if (h.d < px * 0.25) { hit = true; break; }
        z -= max(h.d * 0.92, px * 0.4);
        if (z < -1.3) break;
    }
    float cover = hit ? 1.0 : clamp(1.0 - best / px, 0.0, 1.0);
    if (cover <= 0.0) return float4(0, 0, 0, shade);
    float3 q = float3(p, zbest); float e = 0.012;
    float2 s = float2(1, -1);
    float3 g = normalize(s.xyy * body(q + s.xyy * e, c, L, m, w).d + s.yyx * body(q + s.yyx * e, c, L, m, w).d
                       + s.yxy * body(q + s.yxy * e, c, L, m, w).d + s.xxx * body(q + s.xxx * e, c, L, m, w).d);
    Hit here = body(q, c, L, m, w);
    float open = 0; for (int i = 1; i < 5; i++) { float far = 0.045 * i; open += (far - body(q + g * far, c, L, m, w).d) / far * (0.55 / i); }
    open = clamp(1.0 - open, 0.0, 1.0);
    float3 sun = normalize(float3(-0.45, -0.75, 0.62)), eye = float3(0, 0, 1);
    float lit = clamp(dot(g, sun) * 0.62 + 0.38, 0.0, 1.0), edge = pow(1.0 - clamp(g.z, 0.0, 1.0), 2.4);
    float y = clamp(p.y * 0.42 + 0.5, 0.0, 1.0);                // the same colours at the same height as her lines
    float3 tone = y < 0.5 ? mix(w.top.rgb, w.mid.rgb, y * 2) : mix(w.mid.rgb, w.low.rgb, y * 2 - 1);
    if (here.tool < 0.0 && here.what == 22) tone = w.more.rgb;
    float3 col;
    float shine = pow(max(dot(g, normalize(sun + eye)), 0.0), 40.0);
    if (here.tool < 0.0) col = here.what == 22 ? mix(tone * 0.55, tone, lit) + shine * 0.3 : here.what == 21 ? tone * (0.7 + 0.4 * lit) : mix(float3(0.115, 0.085, 0.165), tone, smoothstep(0.80, 0.45, g.z)) + shine * 0.2;
    else {
        // her own stuff: dark glass, and round it the same bright lines that go round the orb
        float2 l = lane(q, c, L, m); float hand = smoothstep(0.15, 0.85, l.y);
        float at = l.x + 0.05 * g.z, gap = 0.205, f = abs(fract(at / gap) - 0.5) * gap;
        float soft = max(px * 0.9, 0.004), line = smoothstep(soft, -soft, f - 0.044) * (1.0 - hand);
        float rim = smoothstep(0.66, 0.50, g.z), haze = smoothstep(1.0, 0.45, g.z);
        float3 glass = float3(0.115, 0.085, 0.165) + tone * (0.06 + 0.12 * lit + 0.30 * edge);
        float3 palm = mix(float3(0.105, 0.080, 0.170) + tone * float3(0.10, 0.13, 0.17) * haze, tone * 1.04, rim);      // clear glass, lit from within at its edges
        float3 glow = tone * (0.86 + 0.24 * lit) * (0.66 + 0.34 * open);
        col = mix(mix(glass * (0.50 + 0.50 * open), palm, hand), glow, line) + shine * mix(0.20, 0.10, hand);
    }
    float a = cover * here.own;
    return float4(clamp(col, 0.0, 1.0) * a, a + (1 - a) * shade);
}
"""


def _tell() -> None:
    out, raw = {"type_modifier": b"o"}, {"type_modifier": b"n", "c_array_length_in_arg": 3}
    objc.registerMetaDataForSelector(b"NSObject", b"newLibraryWithSource:options:error:", {"arguments": {4: out}})
    objc.registerMetaDataForSelector(b"NSObject", b"newRenderPipelineStateWithDescriptor:error:", {"arguments": {3: out}})
    objc.registerMetaDataForSelector(b"NSObject", b"setFragmentBytes:length:atIndex:", {"arguments": {2: raw}})


class Flesh:
    """One layer with both arms on it. draw() gives it a new picture."""
    _ready: tuple | None = None                          # (device, pipeline, queue), made once

    @classmethod
    def ready(cls):
        if cls._ready is None:
            try:
                names: dict = {}
                metal = objc.loadBundle("Metal", names, "/System/Library/Frameworks/Metal.framework", scan_classes=True)
                objc.loadBundleFunctions(metal, names, [("MTLCreateSystemDefaultDevice", b"@")])
                _tell()
                dev = names["MTLCreateSystemDefaultDevice"]()
                lib, err = dev.newLibraryWithSource_options_error_(CODE, None, None)
                if lib is None:
                    raise RuntimeError(str(err))
                d = objc.lookUpClass("MTLRenderPipelineDescriptor").alloc().init()
                d.setVertexFunction_(lib.newFunctionWithName_("all"))
                d.setFragmentFunction_(lib.newFunctionWithName_("flesh"))
                d.colorAttachments().objectAtIndexedSubscript_(0).setPixelFormat_(80)
                pipe, err = dev.newRenderPipelineStateWithDescriptor_error_(d, None)
                if pipe is None:
                    raise RuntimeError(str(err))
                cls._ready = (dev, pipe, dev.newCommandQueue())
            except Exception as e:                       # no arms then, and everything else goes on
                print(f"[hands: {type(e).__name__} {e}]", file=sys.stderr, flush=True)
                cls._ready = ()
        return cls._ready

    def __init__(self, scale: float = 2.0) -> None:
        self.layer = Q.CAMetalLayer.layer()
        self.layer.setOpaque_(False)
        self.layer.setPixelFormat_(80)
        self.layer.setFramebufferOnly_(True)
        self.layer.setPresentsWithTransaction_(True)     # it moves in the same picture as she does
        self.layer.setColorspace_(Q.CGColorSpaceCreateWithName(Q.kCGColorSpaceSRGB))
        self.layer.setContentsScale_(scale)
        self.layer.setHidden_(True)
        self.layer.setAllowsNextDrawableTimeout_(True)
        self.scale, self.size = scale, (0, 0)
        if self.ready():
            self.layer.setDevice_(self._ready[0])

    def hide(self) -> None:
        self.layer.setHidden_(True)

    def draw(self, cones: list, r: float, tones: list, paint: tuple = (1.0, 1.0, 1.0)) -> bool:
        """cones: (a xyz, radius, b xyz, radius, hand 0 or 1, part), in her radii around her middle, y down, z towards him."""
        if not self.ready() or not cones:
            self.hide()
            return False
        cones = cones[:MOST]
        pad = 0.36
        x0 = min(min(c[0] - c[3], c[4] - c[7]) for c in cones) - pad
        x1 = max(max(c[0] + c[3], c[4] + c[7]) for c in cones) + pad
        y0 = min(min(c[1] - c[3], c[5] - c[7]) for c in cones) - pad
        y1 = max(max(c[1] + c[3], c[5] + c[7]) for c in cones) + pad
        arms = []
        for h in (0, 1):
            own = [c for c in cones if (c[8] > 0.5) == bool(h)]
            arms.append((min(min(c[0] - c[3], c[4] - c[7]) for c in own) - pad, min(min(c[1] - c[3], c[5] - c[7]) for c in own) - pad,
                         max(max(c[0] + c[3], c[4] + c[7]) for c in own) + pad, max(max(c[1] + c[3], c[5] + c[7]) for c in own) + pad) if own else (9, 9, 9, 9))
        step = 32                                        # sizes in steps, so that the pictures behind it are not made anew all the time
        k = r * self.scale
        W, H = (int((b - a) * k) // step * step + 2 * step for a, b in ((x0, x1), (y0, y1)))
        W, H = min(W, 4096), min(H, 4096)
        if (W, H) != self.size:
            self.size = W, H
            self.layer.setDrawableSize_((W, H))
        self.layer.setFrame_(((x0 * r, y0 * r), (W / self.scale, H / self.scale)))
        shot = self.layer.nextDrawable()
        if shot is None:
            return False
        _, pipe, queue = self._ready
        to = objc.lookUpClass("MTLRenderPassDescriptor").renderPassDescriptor()
        c = to.colorAttachments().objectAtIndexedSubscript_(0)
        c.setTexture_(shot.texture())
        c.setLoadAction_(2)
        c.setClearColor_((0.0, 0.0, 0.0, 0.0))
        c.setStoreAction_(1)
        buf = queue.commandBuffer()
        pen = buf.renderCommandEncoderWithDescriptor_(to)
        pen.setRenderPipelineState_(pipe)
        raw = b"".join(struct.pack("<12f", *v[:12]) for v in cones)
        if len(raw) <= 4096:
            pen.setFragmentBytes_length_atIndex_(raw, len(raw), 0)
        t = [(*v[:3], 1.0) for v in tones]
        world = struct.pack("<24f", x0, y0, 0, 0, W, H, len(cones), 1 / k, *t[0], *t[1], *t[2], *paint[:3], 1) + b"".join(struct.pack("<4f", *b) for b in arms)
        pen.setFragmentBytes_length_atIndex_(world, len(world), 1)
        pen.drawPrimitives_vertexStart_vertexCount_(3, 0, 3)
        pen.endEncoding()
        buf.commit()
        buf.waitUntilScheduled()
        shot.present()
        self.layer.setHidden_(False)
        return True
