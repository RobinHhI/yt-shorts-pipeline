"""Bibliothèque de scènes animées (maths / physique). Chaque scène est déterministe, sans clé ni réseau.

Une scène reçoit u dans [0,1] (progression, calée sur la voix par les « ancres ») et t en secondes.
`anchor_u` : progressions auxquelles ont lieu les événements clés ; le script indique, dans `anchors`,
le mot de la narration qui doit tomber à ce moment (même ordre).
"""
from __future__ import annotations

import math

import cv2
import numpy as np

from .common import H, W, glow, hue_color, line_aa, polyline_aa, put_text, smooth


class Scene:
    name = ""
    summary = ""
    params: dict = {}
    anchor_help: list[str] = []
    anchor_u: list[float] = []

    def __init__(self, params: dict | None, duration: float):
        self.p = {**self.params, **(params or {})}
        self.duration = duration

    def render(self, bg: np.ndarray, u: float, t: float) -> np.ndarray:
        raise NotImplementedError


# ------------------------------------------------------------------ 1. pendules doubles (chaos)
class DoublePendulum(Scene):
    name = "double_pendulum"
    summary = "N pendules doubles presque identiques qui divergent : chaos déterministe, effet papillon."
    params = {"n": 60, "delta_deg": 0.001, "angle1_deg": 80, "angle2_deg": 120}
    anchor_help = ["moment où les pendules commencent à se séparer", "moment où c'est le chaos total"]
    SIM_T = 23.0
    PIV = (540, 640)
    L = 215.0

    def __init__(self, params, duration):
        super().__init__(params, duration)
        n = int(self.p["n"])
        a1, a2 = math.radians(self.p["angle1_deg"]), math.radians(self.p["angle2_deg"])
        off = math.radians(self.p["delta_deg"]) * (np.arange(n) - n / 2)
        s = np.array([a1 + off, np.full(n, a2), np.zeros(n), np.zeros(n)])
        hz, T = 600, self.SIM_T + 1
        dt = 1.0 / hz
        out = np.empty((int(T * hz) + 1, 2, n))
        out[0] = s[:2]
        g = 9.81

        def deriv(s):
            t1, t2, w1, w2 = s
            d = t1 - t2
            c, sn = np.cos(d), np.sin(d)
            den = 2 - c * c
            return np.array([w1, w2,
                             (-g * 3 * np.sin(t1) - g * np.sin(t1 - 2 * t2) - 2 * sn * (w2 * w2 + w1 * w1 * c)) / den,
                             (2 * sn * (2 * w1 * w1 + 2 * g * np.cos(t1) + w2 * w2 * c)) / den])

        for i in range(1, len(out)):
            k1 = deriv(s); k2 = deriv(s + dt / 2 * k1); k3 = deriv(s + dt / 2 * k2); k4 = deriv(s + dt * k3)
            s = s + dt / 6 * (k1 + 2 * k2 + 2 * k3 + k4)
            out[i] = s[:2]
        self.x1, self.y1 = np.sin(out[:, 0]), np.cos(out[:, 0])
        self.x2, self.y2 = self.x1 + np.sin(out[:, 1]), self.y1 + np.cos(out[:, 1])
        self.sp = np.sqrt(((self.x2 - self.x2.mean(1, keepdims=True)) ** 2 + (self.y2 - self.y2.mean(1, keepdims=True)) ** 2).mean(1))
        sep = np.argmax(self.sp > 0.08) / hz / self.SIM_T
        cha = np.argmax(self.sp > 0.9) / hz / self.SIM_T
        if not 0 < sep < cha < 1:
            sep, cha = 0.45, 0.6
        self.anchor_u = [float(sep), float(cha)]
        self.cols = [hue_color(i / n * 0.85) for i in range(n)]
        self.trail = np.zeros((H, W, 3), np.uint8)
        self.prev = 0
        self.n = n

    def render(self, bg, u, t):
        px, py = self.PIV
        L = self.L
        cur = min(int(round(u * self.SIM_T * 600)), len(self.x1) - 1)
        self.trail = cv2.subtract(cv2.convertScaleAbs(self.trail, alpha=0.93), (2, 2, 2, 0))
        steps = np.unique(np.linspace(self.prev, cur, 8).astype(int)) if cur > self.prev else np.array([cur])
        for a, b in zip(steps[:-1], steps[1:]):
            for k in range(self.n):
                line_aa(self.trail, (px + L * self.x2[a, k], py + L * self.y2[a, k]),
                        (px + L * self.x2[b, k], py + L * self.y2[b, k]), self.cols[k], 3)
        self.prev = cur
        frame = cv2.add(cv2.add(bg, self.trail), glow(self.trail))
        arms = frame.copy()
        for k in range(self.n):
            c = self.cols[k]
            a = (int(px + L * self.x1[cur, k]), int(py + L * self.y1[cur, k]))
            b = (int(px + L * self.x2[cur, k]), int(py + L * self.y2[cur, k]))
            cv2.line(arms, (px, py), a, c, 2, cv2.LINE_AA)
            cv2.line(arms, a, b, c, 2, cv2.LINE_AA)
            cv2.circle(arms, b, 7, (255, 255, 255), -1, cv2.LINE_AA)
        frame = cv2.addWeighted(frame, 0.45, arms, 0.55, 0)
        cv2.circle(frame, (px, py), 10, (255, 255, 255), -1, cv2.LINE_AA)
        v = min(1.0, float(self.sp[cur]) / 1.2)
        x0, x1, y = 380, 1020, 1118
        put_text(frame, "DISPERSION", 60, y - 2, 38, anchor="l")
        cv2.rectangle(frame, (x0, y - 16), (x1, y + 16), (60, 60, 60), -1)
        cv2.rectangle(frame, (x0, y - 16), (int(x0 + (x1 - x0) * v), y + 16), (int(255 * (1 - v)) + 40, 200 - int(120 * v), 60 + int(195 * v)), -1)
        cv2.rectangle(frame, (x0, y - 16), (x1, y + 16), (255, 255, 255), 2, cv2.LINE_AA)
        return frame


# ------------------------------------------------------------------ 2. séries de Fourier (épicycles)
def _shape(name: str, n: int = 512) -> np.ndarray:
    t = np.linspace(0, 2 * np.pi, n, endpoint=False)
    if name == "heart":
        x = 16 * np.sin(t) ** 3
        y = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t))
    elif name == "star":
        pts = [(math.sin(2 * math.pi * k / 5), -math.cos(2 * math.pi * k / 5)) for k in (0, 2, 4, 1, 3, 0)]
        per = n // 5
        xs, ys = [], []
        for a, b in zip(pts[:-1], pts[1:]):
            for j in range(per):
                f = j / per
                xs.append(a[0] + (b[0] - a[0]) * f); ys.append(a[1] + (b[1] - a[1]) * f)
        x, y = np.array(xs), np.array(ys)
    else:  # carré arrondi / signal carré
        x = np.sign(np.sin(t)) * np.abs(np.sin(t)) ** 0.2
        y = np.sign(np.cos(t)) * np.abs(np.cos(t)) ** 0.2
    z = x + 1j * y
    z = z - z.mean()
    return z / np.abs(z).max()


class Fourier(Scene):
    name = "fourier"
    summary = "Une forme (cœur, étoile…) dessinée par des cercles qui tournent : série de Fourier, de 2 à 60 cercles."
    params = {"shape": "heart", "circles": [2, 6, 60]}
    anchor_help = ["passage du premier au deuxième nombre de cercles", "passage au troisième (forme quasi parfaite)"]
    anchor_u = [0.25, 0.6]
    C = (540, 640)
    R = 330.0

    def __init__(self, params, duration):
        super().__init__(params, duration)
        z = _shape(self.p["shape"])
        n = len(z)
        c = np.fft.fft(z) / n
        k = np.fft.fftfreq(n, 1.0 / n)
        order = np.argsort(-np.abs(c))
        self.c, self.k = c[order], k[order]

    def _pos(self, tau: np.ndarray, K: int) -> np.ndarray:
        return (self.c[:K] * np.exp(2j * np.pi * np.outer(tau, self.k[:K]))).sum(1)

    def render(self, bg, u, t):
        a1, a2 = self.anchor_u
        ks = self.p["circles"]
        K = ks[0] if u < a1 else ks[1] if u < a2 else ks[2]
        K = min(K, len(self.c))
        tau = t / 6.0
        cx, cy = self.C
        layer = np.zeros((H, W, 3), np.uint8)
        trail = self._pos(tau - np.linspace(0, 1, 420), K)
        pts = np.stack([cx + self.R * trail.real, cy + self.R * trail.imag], 1)
        for i in range(0, 420 - 20, 20):
            f = 1 - i / 420
            polyline_aa(layer, pts[i:i + 21], hue_color(0.92 - 0.1 * (1 - f), 0.7, 0.35 + 0.65 * f), 4 if i < 100 else 3)
        frame = cv2.add(cv2.add(bg, layer), glow(layer, 1.4))
        # cercles
        pos = 0j
        over = frame.copy()
        for j in range(K):
            r = abs(self.c[j])
            nxt = pos + self.c[j] * np.exp(2j * np.pi * self.k[j] * tau)
            if j > 0 and r * self.R > 3:
                cv2.circle(over, (int(cx + self.R * pos.real), int(cy + self.R * pos.imag)), int(r * self.R), (200, 200, 200), 1, cv2.LINE_AA)
            if j < 60:
                cv2.line(over, (int(cx + self.R * pos.real), int(cy + self.R * pos.imag)), (int(cx + self.R * nxt.real), int(cy + self.R * nxt.imag)), (255, 255, 255), 1, cv2.LINE_AA)
            pos = nxt
        frame = cv2.addWeighted(frame, 0.5, over, 0.5, 0)
        cv2.circle(frame, (int(cx + self.R * pos.real), int(cy + self.R * pos.imag)), 9, (255, 255, 255), -1, cv2.LINE_AA)
        put_text(frame, f"{K} cercles", 540, 1112, 52, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 3. phyllotaxie (angle d'or)
class Phyllotaxis(Scene):
    name = "phyllotaxis"
    summary = "Tournesol : les graines placées à 137,5° (angle d'or) ; un léger écart d'angle crée des vides."
    params = {"seeds": 1200, "bad_angle": 137.0}
    anchor_help = ["moment où l'angle est légèrement modifié", "moment où l'on revient à 137,5°"]
    anchor_u = [0.45, 0.75]
    C = (540, 680)

    def __init__(self, params, duration):
        super().__init__(params, duration)
        n = int(self.p["seeds"])
        self.cols = [hue_color(0.08 + 0.12 * (i / n) + 0.0, 0.9, 1.0) for i in range(n)]
        self.cols = [hue_color(0.62 - 0.5 * (i / n), 0.8, 1.0) for i in range(n)]

    def render(self, bg, u, t):
        a1, a2 = self.anchor_u
        n = int(self.p["seeds"])
        good, bad = 137.50776, float(self.p["bad_angle"])
        bump = smooth((u - a1) / 0.08) * (1 - smooth((u - a2) / 0.08))
        ang = math.radians(good + (bad - good) * bump)
        count = int(n * smooth(u / 0.3)) if u < 0.3 else n
        count = max(count, 1)
        i = np.arange(count)
        r = 400.0 / math.sqrt(n) * np.sqrt(i)
        th = i * ang
        xs, ys = self.C[0] + r * np.cos(th), self.C[1] + r * np.sin(th)
        layer = np.zeros((H, W, 3), np.uint8)
        for k in range(count):
            cv2.circle(layer, (int(xs[k]), int(ys[k])), 2 + int(k / 400), self.cols[k], -1, cv2.LINE_AA)
        frame = cv2.add(cv2.add(bg, layer), glow(layer, 0.9))
        deg = good + (bad - good) * bump
        put_text(frame, f"angle : {deg:.1f}°".replace(".", ","), 540, 1112, 52, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 4. planche de Galton (loi normale)
class Galton(Scene):
    name = "galton"
    summary = "Billes qui tombent entre des clous : la courbe en cloche (loi normale) émerge du hasard."
    params = {"balls": 450, "rows": 12, "seed": 7}
    anchor_help = ["moment où la courbe en cloche théorique s'affiche"]
    anchor_u = [0.8]
    X0, Y0, DX, DY = 540, 330, 70.0, 50.0
    FALL = 1.5

    def __init__(self, params, duration):
        super().__init__(params, duration)
        rng = np.random.default_rng(int(self.p["seed"]))
        self.M, self.R = int(self.p["balls"]), int(self.p["rows"])
        self.bits = rng.integers(0, 2, (self.M, self.R)) * 2 - 1  # -1 gauche, +1 droite
        self.cum = np.concatenate([np.zeros((self.M, 1)), np.cumsum(self.bits, 1) * 0.5], 1)  # x en unités de DX
        self.land = np.arange(self.M) / self.M * 0.78  # fraction de u où la bille est lâchée
        self.final = np.bincount(((self.cum[:, -1] * 2 + self.R) / 2).astype(int), minlength=self.R + 1)

    def render(self, bg, u, t):
        frame = bg.copy()
        X0, Y0, DX, DY, R = self.X0, self.Y0, self.DX, self.DY, self.R
        for r in range(R):
            for j in range(r + 1):
                cv2.circle(frame, (int(X0 + (j - r / 2) * DX), int(Y0 + r * DY)), 5, (190, 190, 190), -1, cv2.LINE_AA)
        fall_u = self.FALL / max(self.duration, 1)
        s = (u - self.land) / fall_u  # 0..1 pendant la chute
        counts = np.zeros(R + 1)
        landed = s >= 1
        bins = ((self.cum[:, -1] * 2 + R) / 2).astype(int)
        np.add.at(counts, bins[landed], 1)
        base = int(Y0 + R * DY + 30)
        hmax, fm = 210.0, float(self.final.max())
        for b in range(R + 1):
            x = int(X0 + (b - R / 2) * DX)
            h = int(counts[b] / fm * hmax)
            cv2.rectangle(frame, (x - 30, base - h), (x + 30, base), (240, 190, 70), -1)
            cv2.rectangle(frame, (x - 30, base - h), (x + 30, base), (255, 255, 255), 1, cv2.LINE_AA)
        for k in np.nonzero((s > 0) & (s < 1))[0]:
            rr = s[k] * R
            r0 = int(rr)
            f = rr - r0
            x = X0 + (self.cum[k, r0] + (self.cum[k, min(r0 + 1, R)] - self.cum[k, r0]) * f) * DX
            y = Y0 + rr * DY - 24 + 0 * f
            cv2.circle(frame, (int(x), int(y)), 9, (80, 90, 255), -1, cv2.LINE_AA)
        if u >= self.anchor_u[0] - 0.03:
            a = smooth((u - (self.anchor_u[0] - 0.03)) / 0.06)
            from math import comb
            pm = np.array([comb(R, b) / 2 ** R for b in range(R + 1)])
            xs = np.linspace(-R / 2, R / 2, 120)
            sig = math.sqrt(R) / 2
            ys = np.exp(-xs ** 2 / (2 * sig ** 2)) * pm.max() * self.M / fm * hmax
            pts = np.stack([X0 + xs * DX, base - ys], 1)
            over = frame.copy()
            polyline_aa(over, pts, (60, 60, 255), 6)
            frame = cv2.addWeighted(frame, 1 - a, over, a, 0)
        n_in = int(landed.sum())
        put_text(frame, f"{n_in} billes", 540, 1112, 52, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 5. interférences d'ondes
class Waves(Scene):
    name = "waves"
    summary = "Deux sources d'ondes : les franges d'interférence changent quand on écarte les sources."
    params = {"d_min": 90.0, "d_max": 360.0, "wavelength": 46.0}
    anchor_help = ["début de l'écartement des sources", "fin de l'écartement"]
    anchor_u = [0.3, 0.7]
    Y0, Y1 = 270, 1090

    def __init__(self, params, duration):
        super().__init__(params, duration)
        gh, gw = (self.Y1 - self.Y0) // 4, W // 4
        yy, xx = np.mgrid[0:gh, 0:gw]
        self.X, self.Y = xx * 4.0 + 2, yy * 4.0 + 2

    def render(self, bg, u, t):
        a1, a2 = self.anchor_u
        d = self.p["d_min"] + (self.p["d_max"] - self.p["d_min"]) * smooth((u - a1) / max(a2 - a1, 1e-3))
        cy = (self.Y1 - self.Y0) / 2
        s1, s2 = (W / 2 - d / 2, cy), (W / 2 + d / 2, cy)
        k = 2 * np.pi / self.p["wavelength"]
        om = 2 * np.pi * 0.7 * t
        r1 = np.hypot(self.X - s1[0], self.Y - s1[1]); r2 = np.hypot(self.X - s2[0], self.Y - s2[1])
        f = np.sin(k * r1 - om) / np.sqrt(1 + r1 / 60) + np.sin(k * r2 - om) / np.sqrt(1 + r2 / 60)
        img = np.clip((f / 1.6 + 1) * 127.5, 0, 255).astype(np.uint8)
        col = cv2.applyColorMap(cv2.resize(img, (W, self.Y1 - self.Y0), interpolation=cv2.INTER_CUBIC), cv2.COLORMAP_INFERNO)
        frame = bg.copy()
        frame[self.Y0:self.Y1] = col
        for s in (s1, s2):
            cv2.circle(frame, (int(s[0]), int(s[1] + self.Y0)), 12, (255, 255, 255), -1, cv2.LINE_AA)
        cv2.rectangle(frame, (0, self.Y0), (W - 1, self.Y1), (255, 255, 255), 2)
        put_text(frame, f"écart entre les sources : {int(d / 10)} cm", 540, 1135, 44, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 6. courbes de Lissajous
class Lissajous(Scene):
    name = "lissajous"
    summary = "Figures de Lissajous : deux oscillations perpendiculaires, le rapport des fréquences dessine la figure."
    params = {"ratios": [[1, 2], [3, 2], [3, 4], [5, 4]]}
    anchor_help = ["passage au 2e rapport", "passage au 3e rapport", "passage au 4e rapport"]
    anchor_u = [0.28, 0.55, 0.8]

    def render(self, bg, u, t):
        ratios = self.p["ratios"]
        idx = sum(1 for a in self.anchor_u[:len(ratios) - 1] if u >= a)
        a, b = ratios[min(idx, len(ratios) - 1)]
        s = np.linspace(0, 2 * np.pi, 1600)
        ph = 2 * np.pi * 0.12 * t
        x = 540 + 420 * np.sin(a * s + ph)
        y = 640 + 360 * np.sin(b * s)
        layer = np.zeros((H, W, 3), np.uint8)
        for i in range(0, 1600 - 40, 40):
            polyline_aa(layer, np.stack([x[i:i + 41], y[i:i + 41]], 1), hue_color(i / 1600 + t * 0.05, 0.75, 1.0), 4)
        frame = cv2.add(cv2.add(bg, layer), glow(layer, 1.5))
        put_text(frame, f"rapport {a} : {b}", 540, 1112, 56, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 7. lois de Kepler (aires égales)
class Kepler(Scene):
    name = "kepler"
    summary = "Orbite elliptique : la planète va plus vite près du Soleil ; secteurs d'aires égales en temps égaux (2e loi de Kepler)."
    params = {"e": 0.6, "period": 5.0}
    anchor_help = ["moment où les secteurs d'aires égales commencent à se dessiner"]
    anchor_u = [0.4]
    A, CY = 380.0, 640.0

    def _xy(self, M):
        e = self.p["e"]
        E = np.array(M, dtype=float)
        for _ in range(8):
            E = E - (E - e * np.sin(E) - M) / (1 - e * np.cos(E))
        x = self.A * (np.cos(E) - e)          # origine = Soleil (foyer)
        y = self.A * math.sqrt(1 - e * e) * np.sin(E)
        return 540 + self.A * e + x, self.CY + y

    def __init__(self, params, duration):
        super().__init__(params, duration)
        self.t0 = None

    def render(self, bg, u, t):
        e, P = self.p["e"], self.p["period"]
        sx, sy = 540 + self.A * e, self.CY
        frame = bg.copy()
        Ms = np.linspace(0, 2 * np.pi, 360)
        ox, oy = self._xy(Ms)
        polyline_aa(frame, np.stack([ox, oy], 1), (150, 150, 150), 2)
        M = 2 * np.pi * t / P
        if u >= self.anchor_u[0]:
            if self.t0 is None:
                self.t0 = t
            n_sec, w = 12, P / 12
            k = int((t - self.t0) / w)
            over = frame.copy()
            for j in range(min(k + 1, n_sec)):
                a = 2 * np.pi * (self.t0 + j * w) / P
                b = a + 2 * np.pi / n_sec if j < k or k >= n_sec else M
                if j == k and k < n_sec:
                    b = M
                ms = np.linspace(a, b, 24)
                px, py = self._xy(ms)
                poly = np.array([[sx, sy], *zip(px, py)], np.int32)
                cv2.fillPoly(over, [poly], hue_color(j / n_sec * 0.9, 0.7, 1.0), cv2.LINE_AA)
            frame = cv2.addWeighted(frame, 0.45, over, 0.55, 0)
        px, py = self._xy(np.array([M]))
        cv2.line(frame, (int(sx), int(sy)), (int(px[0]), int(py[0])), (255, 255, 255), 2, cv2.LINE_AA)
        cv2.circle(frame, (int(sx), int(sy)), 22, (60, 200, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, (int(px[0]), int(py[0])), 13, (255, 255, 255), -1, cv2.LINE_AA)
        put_text(frame, "Soleil", int(sx), int(sy) + 48, 30)
        put_text(frame, "aires égales en temps égaux" if u >= self.anchor_u[0] else "orbite d'une planète", 540, 1112, 46, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 8. rebonds et énergie
class Bounce(Scene):
    name = "bounce"
    summary = "Trois balles de coefficient de restitution différent : rebonds de plus en plus bas, qui s'arrêtent en un temps fini."
    params = {"e": [0.9, 0.7, 0.5]}
    anchor_help = []
    anchor_u = []
    H0, FLOOR, R = 700.0, 1010, 46

    def _y(self, ts, e):
        t0 = math.sqrt(2 * self.H0 / 972.0)
        if ts < t0:
            return self.H0 - 0.5 * 972.0 * ts * ts
        ts -= t0
        k = 0
        while True:
            dur = 2 * t0 * e ** (k + 1)
            if dur < 0.02:
                return 0.0
            if ts < dur:
                v = 972.0 * t0 * e ** (k + 1)
                return v * ts - 0.5 * 972.0 * ts * ts
            ts -= dur
            k += 1

    def __init__(self, params, duration):
        super().__init__(params, duration)
        self.trail = np.zeros((H, W, 3), np.uint8)

    def render(self, bg, u, t):
        es = self.p["e"]
        xs = [240, 540, 840][:len(es)]
        cols = [hue_color(0.55), hue_color(0.12), hue_color(0.95)]
        self.trail = cv2.subtract(cv2.convertScaleAbs(self.trail, alpha=0.96), (1, 1, 1, 0))
        frame_pts = []
        for x, e, c in zip(xs, es, cols):
            for sub in range(3):
                ys = self._y(t - (2 - sub) / (3 * 30), e)
                cv2.circle(self.trail, (x, int(self.FLOOR - self.R - ys)), 4, c, -1, cv2.LINE_AA)
            frame_pts.append((x, self._y(t, e), c, e))
        frame = cv2.add(bg, self.trail)
        cv2.line(frame, (60, self.FLOOR), (1020, self.FLOOR), (255, 255, 255), 4, cv2.LINE_AA)
        for x, y, c, e in frame_pts:
            sq = 1.0 if y > 3 else 0.8
            cv2.ellipse(frame, (x, int(self.FLOOR - self.R * sq - y)), (int(self.R / sq), int(self.R * sq)), 0, 0, 360, c, -1, cv2.LINE_AA)
            put_text(frame, f"e = {e:.1f}".replace(".", ","), x, 1112, 40, c)
        return frame


# ------------------------------------------------------------------ 9. ensemble de Mandelbrot (zoom)
class Mandelbrot(Scene):
    name = "mandelbrot"
    summary = "Zoom infini dans l'ensemble de Mandelbrot (z → z² + c)."
    params = {"center": [-0.743643887037151, 0.131825904205330], "zoom_decades": 4.2}
    anchor_help = ["moment où le zoom commence"]
    anchor_u = [0.35]
    Y0, Y1 = 270, 1090

    def __init__(self, params, duration):
        super().__init__(params, duration)
        gh, gw = (self.Y1 - self.Y0) // 3, W // 3
        self.gw, self.gh = gw, gh
        self.px = (np.arange(gw) - gw / 2) / gw
        self.py = (np.arange(gh) - gh / 2) / gw

    def render(self, bg, u, t):
        a = self.anchor_u[0]
        z = smooth((u - a) / (1 - a)) if u > a else 0.0
        decades = self.p["zoom_decades"] * z
        scale = 3.2 * 10 ** (-decades)
        cx, cy = (-0.5, 0.0) if z == 0 else (
            -0.5 + (self.p["center"][0] + 0.5) * smooth(min(z * 3, 1)),
            0.0 + self.p["center"][1] * smooth(min(z * 3, 1)))
        c = (cx + self.px[None, :] * scale) + 1j * (cy + self.py[:, None] * scale)
        zz = np.zeros_like(c)
        it = np.zeros(c.shape, np.float32)
        alive = np.ones(c.shape, bool)
        maxit = int(90 + 70 * decades)
        for i in range(maxit):
            zz[alive] = zz[alive] ** 2 + c[alive]
            esc = alive & (np.abs(zz) > 4)
            it[esc] = i + 1 - np.log2(np.log(np.abs(zz[esc])) / np.log(4) + 1e-9)
            alive &= ~esc
        v = np.where(alive, 0, (np.sqrt(it) * 28 + t * 12) % 256).astype(np.uint8)
        col = cv2.applyColorMap(cv2.resize(v, (W, self.Y1 - self.Y0), interpolation=cv2.INTER_CUBIC), cv2.COLORMAP_TWILIGHT_SHIFTED)
        mask = cv2.resize(alive.astype(np.uint8) * 255, (W, self.Y1 - self.Y0), interpolation=cv2.INTER_LINEAR)
        col[mask > 200] = (10, 5, 5)
        frame = bg.copy()
        frame[self.Y0:self.Y1] = col
        cv2.rectangle(frame, (0, self.Y0), (W - 1, self.Y1), (255, 255, 255), 2)
        put_text(frame, f"zoom ×{int(10 ** decades):,}".replace(",", " "), 540, 1135, 46, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 10. paradoxe des anniversaires
class Birthday(Scene):
    name = "birthday"
    summary = "Probabilité que deux personnes partagent leur anniversaire selon le nombre de personnes : 50,7 % à 23, 99 % à 57."
    params = {}
    anchor_help = ["moment où N atteint 23 personnes", "moment où N atteint 57 personnes"]
    anchor_u = [0.37, 0.8]
    X0, X1, Y0, Y1 = 130, 990, 330, 1030

    @staticmethod
    def prob(n):
        p = 1.0
        for k in range(n):
            p *= (365 - k) / 365
        return 1 - p

    def render(self, bg, u, t):
        frame = bg.copy()
        N = float(np.interp(u, [0, self.anchor_u[0], self.anchor_u[1], 1], [1, 23, 57, 60]))
        X0, X1, Y0, Y1 = self.X0, self.X1, self.Y0, self.Y1
        for pc in (0, 25, 50, 75, 100):
            y = int(Y1 - (Y1 - Y0) * pc / 100)
            cv2.line(frame, (X0, y), (X1, y), (90, 90, 90), 1, cv2.LINE_AA)
            put_text(frame, f"{pc} %", 70, y, 30)
        for n in (10, 20, 30, 40, 50, 60):
            x = int(X0 + (X1 - X0) * n / 60)
            put_text(frame, str(n), x, Y1 + 36, 30)
        ns = np.arange(1, int(N) + 1)
        if len(ns):
            ps = np.array([self.prob(int(n)) for n in ns])
            pts = np.stack([X0 + (X1 - X0) * ns / 60, Y1 - (Y1 - Y0) * ps], 1)
            layer = np.zeros_like(frame)
            if len(pts) > 1:
                polyline_aa(layer, pts, (255, 200, 60), 6)
            frame = cv2.add(frame, layer)
            frame = cv2.add(frame, glow(layer, 1.0))
            cur = self.prob(int(N))
            cx, cy = int(pts[-1][0]), int(pts[-1][1])
            cv2.circle(frame, (cx, cy), 14, (255, 255, 255), -1, cv2.LINE_AA)
            put_text(frame, f"{int(N)} personnes : {cur * 100:.1f} %".replace(".", ","), 540, 1135, 50, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 11. Monty Hall
class MontyHall(Scene):
    name = "monty_hall"
    summary = "Problème de Monty Hall : simulation de parties, changer de porte gagne 2 fois sur 3."
    params = {"games": 3000, "seed": 3}
    anchor_help = ["moment où la simulation démarre"]
    anchor_u = [0.5]

    def __init__(self, params, duration):
        super().__init__(params, duration)
        rng = np.random.default_rng(int(self.p["seed"]))
        n = int(self.p["games"])
        car, pick = rng.integers(0, 3, n), rng.integers(0, 3, n)
        self.stay = np.cumsum(car == pick)
        self.switch = np.cumsum(car != pick)

    def render(self, bg, u, t):
        frame = bg.copy()
        for i, x in enumerate((240, 540, 840)):
            cv2.rectangle(frame, (x - 90, 290), (x + 90, 560), (60, 110, 190), -1)
            cv2.rectangle(frame, (x - 90, 290), (x + 90, 560), (255, 255, 255), 3, cv2.LINE_AA)
            cv2.circle(frame, (x + 55, 430), 9, (60, 220, 255), -1, cv2.LINE_AA)
            put_text(frame, str(i + 1), x, 400, 90)
        n = int(self.p["games"])
        a = self.anchor_u[0]
        g = int(n * smooth((u - a) / 0.4)) if u > a else 0
        ps = self.stay[g - 1] / g if g else 0.0
        pw = self.switch[g - 1] / g if g else 0.0
        base, hmax = 1030, 380
        for x, v, c, lab in ((330, ps, hue_color(0.0, 0.8), "RESTER"), (750, pw, hue_color(0.38, 0.8), "CHANGER")):
            h = int(hmax * v)
            cv2.rectangle(frame, (x - 120, base - h), (x + 120, base), c, -1)
            cv2.rectangle(frame, (x - 120, base - hmax), (x + 120, base), (255, 255, 255), 2, cv2.LINE_AA)
            put_text(frame, f"{v * 100:.1f} %".replace(".", ","), x, base - hmax - 34, 48, (255, 214, 64))
            put_text(frame, lab, x, base + 40, 40)
        put_text(frame, f"{g} parties simulées", 540, 1135, 44, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 12. loi des grands nombres
class LargeNumbers(Scene):
    name = "large_numbers"
    summary = "Proportion de « pile » sur de nombreuses séries de lancers : elle converge vers 50 % (loi des grands nombres)."
    params = {"runs": 14, "flips": 10000, "seed": 11}
    anchor_help = ["moment où l'entonnoir théorique (± 1/√n) apparaît"]
    anchor_u = [0.6]
    X0, X1, Y0, Y1 = 130, 990, 330, 1030

    def __init__(self, params, duration):
        super().__init__(params, duration)
        rng = np.random.default_rng(int(self.p["seed"]))
        r, n = int(self.p["runs"]), int(self.p["flips"])
        self.prop = np.cumsum(rng.integers(0, 2, (r, n)), 1) / np.arange(1, n + 1)
        self.n = n

    def _x(self, k):
        return self.X0 + (self.X1 - self.X0) * np.log10(k) / np.log10(self.n)

    def _y(self, p):
        return self.Y1 - (self.Y1 - self.Y0) * np.clip((p - 0.2) / 0.6, 0, 1)

    def render(self, bg, u, t):
        frame = bg.copy()
        for p in (0.2, 0.35, 0.5, 0.65, 0.8):
            y = int(self._y(p))
            cv2.line(frame, (self.X0, y), (self.X1, y), (255, 255, 255) if p == 0.5 else (90, 90, 90), 2 if p == 0.5 else 1, cv2.LINE_AA)
            put_text(frame, f"{int(p * 100)} %", 70, y, 30)
        for k in (1, 10, 100, 1000, 10000):
            put_text(frame, f"{k:,}".replace(",", " "), int(self._x(k)), self.Y1 + 36, 28)
        kmax = max(2, int(10 ** (math.log10(self.n) * min(1.0, u / 0.85))))
        ks = np.unique(np.logspace(0, math.log10(kmax), 220).astype(int))
        layer = np.zeros_like(frame)
        for i in range(self.prop.shape[0]):
            pts = np.stack([self._x(ks), self._y(self.prop[i, ks - 1])], 1)
            polyline_aa(layer, pts, hue_color(i / self.prop.shape[0] * 0.85), 3)
        frame = cv2.add(frame, layer)
        a = self.anchor_u[0]
        if u >= a:
            al = smooth((u - a) / 0.06)
            kk = np.unique(np.logspace(0, math.log10(self.n), 200).astype(int))
            up = self._y(0.5 + 1 / np.sqrt(kk)); dn = self._y(0.5 - 1 / np.sqrt(kk))
            over = frame.copy()
            polyline_aa(over, np.stack([self._x(kk), up], 1), (255, 255, 255), 3)
            polyline_aa(over, np.stack([self._x(kk), dn], 1), (255, 255, 255), 3)
            frame = cv2.addWeighted(frame, 1 - al, over, al, 0)
        put_text(frame, f"{kmax:,} lancers".replace(",", " "), 540, 1135, 46, (255, 214, 64))
        return frame


# ------------------------------------------------------------------ 13. ondes stationnaires (corde)
class StandingWaves(Scene):
    name = "standing_waves"
    summary = "Corde vibrante : modes 1, 2, 3, 4 ; nœuds immobiles ; fréquence = multiple de la fondamentale."
    params = {"modes": [1, 2, 3, 4]}
    anchor_help = ["passage au mode 2", "passage au mode 3", "passage au mode 4"]
    anchor_u = [0.2, 0.4, 0.55]

    def render(self, bg, u, t):
        modes = self.p["modes"]
        idx = sum(1 for a in self.anchor_u[:len(modes) - 1] if u >= a)
        n = modes[min(idx, len(modes) - 1)]
        x = np.linspace(90, 990, 300)
        xs = (x - 90) / 900
        env = np.sin(n * np.pi * xs)
        amp = 250 * np.cos(2 * np.pi * 0.5 * n * t)
        layer = np.zeros((H, W, 3), np.uint8)
        polyline_aa(layer, np.stack([x, 640 - amp * env], 1), hue_color(0.55 + 0.08 * n, 0.8), 8)
        frame = cv2.add(cv2.add(bg, layer), glow(layer, 1.4))
        for sgn in (1, -1):
            pts = np.stack([x, 640 - sgn * 250 * np.abs(env)], 1).astype(np.int32)
            for i in range(0, 299, 8):
                cv2.line(frame, tuple(pts[i]), tuple(pts[i + 1]), (150, 150, 150), 1, cv2.LINE_AA)
        for j in range(n + 1):
            cv2.circle(frame, (int(90 + 900 * j / n), 640), 13, (60, 60, 255), -1, cv2.LINE_AA)
            cv2.circle(frame, (int(90 + 900 * j / n), 640), 13, (255, 255, 255), 2, cv2.LINE_AA)
        put_text(frame, f"mode {n} : {n} × la fréquence de base" if n > 1 else "mode 1 : fréquence de base", 540, 1112, 44, (255, 214, 64))
        put_text(frame, "● nœuds (ne bougent jamais)", 540, 1160, 32)
        return frame




SCENES = {c.name: c for c in (DoublePendulum, Fourier, Phyllotaxis, Galton, Waves, Lissajous, Kepler, Bounce,
                              Mandelbrot, Birthday, MontyHall, LargeNumbers, StandingWaves)}


def catalog() -> list[dict]:
    return [{"scene": c.name, "summary": c.summary, "params": c.params, "anchors": c.anchor_help}
            for c in SCENES.values()]
