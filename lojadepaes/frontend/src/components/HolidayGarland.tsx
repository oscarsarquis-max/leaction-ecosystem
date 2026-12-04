import { useEffect, useMemo } from "react";
import "./holiday-garland.css";

/**
 * Guirlanda de Natal da página principal: festão de pinheiro no canto superior esquerdo,
 * descendo pela margem esquerda, com bolas vermelhas e verdes.
 *
 * - Só decoração: aria-hidden, sem clique (pointer-events: none).
 * - Rola com a página (position: absolute), nunca fica fixa por cima do conteúdo.
 * - Fica na margem: a largura acompanha o espaço livre à esquerda do conteúdo.
 * - Aparece sozinha de 20/11 a 06/01 (Dia de Reis); fora disso não renderiza nada.
 */

export function isHolidaySeason(now: Date = new Date()): boolean {
  const month = now.getMonth() + 1;
  const day = now.getDate();
  return (month === 11 && day >= 20) || month === 12 || (month === 1 && day <= 6);
}

type Point = { x: number; y: number; angle: number };

/** Gerador determinístico: a guirlanda é sempre a mesma, sem "piscar" entre renderizações. */
function seeded(seed: number) {
  let value = seed;
  return () => {
    value = (value * 16807) % 2147483647;
    return (value - 1) / 2147483646;
  };
}

const NEEDLE_COLORS = ["#1f4d2b", "#2a5e35", "#346d3e", "#3f7a47", "#24552f"];

function needles(points: Point[], seed: number, spread: number) {
  const random = seeded(seed);
  const lines: Array<{ x1: number; y1: number; x2: number; y2: number; color: string; width: number }> = [];
  for (const point of points) {
    for (let i = 0; i < 11; i += 1) {
      const angle = point.angle + (random() - 0.5) * Math.PI * 1.6 + (i % 2 ? Math.PI : 0);
      const length = spread * (0.5 + random() * 0.6);
      const ox = (random() - 0.5) * 3;
      const oy = (random() - 0.5) * 3;
      lines.push({
        x1: point.x + ox,
        y1: point.y + oy,
        x2: point.x + ox + Math.cos(angle) * length,
        y2: point.y + oy + Math.sin(angle) * length,
        color: NEEDLE_COLORS[Math.floor(random() * NEEDLE_COLORS.length)],
        width: 1.4 + random() * 0.8,
      });
    }
  }
  return lines;
}

function sidePath(): Point[] {
  const points: Point[] = [];
  for (let y = 4; y <= 592; y += 3.5) {
    const t = y / 590;
    const x = 15 + Math.sin(t * Math.PI * 3) * 4 - t * 3;
    points.push({ x, y, angle: Math.PI / 2 });
  }
  return points;
}

function topPath(): Point[] {
  const points: Point[] = [];
  for (let x = 0; x <= 250; x += 3.5) {
    const t = x / 250;
    const y = 15 + Math.sin(t * Math.PI) * 5;
    points.push({ x, y, angle: 0 });
  }
  return points;
}

type Ball = { x: number; y: number; r: number; string: number; color: "red" | "green"; delay: number };

/** Bolas da margem (coordenadas do desenho de 80 x 600). */
const SIDE_BALLS: Ball[] = [
  { x: 40, y: 92, r: 15, string: 12, color: "red", delay: 0 },
  { x: 44, y: 172, r: 12, string: 18, color: "green", delay: 0.6 },
  { x: 40, y: 250, r: 16, string: 10, color: "red", delay: 1.2 },
  { x: 45, y: 334, r: 12, string: 20, color: "green", delay: 0.3 },
  { x: 40, y: 420, r: 15, string: 12, color: "red", delay: 0.9 },
  { x: 44, y: 510, r: 12, string: 16, color: "green", delay: 1.5 },
];

/** Bolinhas do festão de cima (coordenadas do desenho de 260 x 50). */
const TOP_BALLS: Ball[] = [
  { x: 82, y: 24, r: 7, string: 6, color: "green", delay: 0.4 },
  { x: 140, y: 26, r: 8, string: 7, color: "red", delay: 1 },
  { x: 198, y: 24, r: 7, string: 6, color: "green", delay: 0.2 },
];

function Bauble({ ball, id }: { ball: Ball; id: string }) {
  const cy = ball.y + ball.string + ball.r;
  return (
    <g className="xg-ball" style={{ transformOrigin: `${ball.x}px ${ball.y}px`, animationDelay: `${ball.delay}s` }}>
      <line x1={ball.x} y1={ball.y} x2={ball.x} y2={cy - ball.r - 2} stroke="#b08d3c" strokeWidth={0.8} />
      <rect x={ball.x - ball.r * 0.28} y={cy - ball.r - 3.2} width={ball.r * 0.56} height={3.6} rx={1} fill="#c9a24a" />
      <circle cx={ball.x} cy={cy} r={ball.r} fill={`url(#${id}-${ball.color})`} />
      <ellipse
        cx={ball.x - ball.r * 0.35}
        cy={cy - ball.r * 0.38}
        rx={ball.r * 0.28}
        ry={ball.r * 0.18}
        fill="#ffffff"
        opacity={0.55}
        transform={`rotate(-30 ${ball.x - ball.r * 0.35} ${cy - ball.r * 0.38})`}
      />
    </g>
  );
}

function Gradients({ id }: { id: string }) {
  return (
    <defs>
      <radialGradient id={`${id}-red`} cx="35%" cy="30%" r="75%">
        <stop offset="0%" stopColor="#e2554a" />
        <stop offset="55%" stopColor="#b3261e" />
        <stop offset="100%" stopColor="#6e1410" />
      </radialGradient>
      <radialGradient id={`${id}-green`} cx="35%" cy="30%" r="75%">
        <stop offset="0%" stopColor="#5fae6a" />
        <stop offset="55%" stopColor="#2f6b3a" />
        <stop offset="100%" stopColor="#163a1f" />
      </radialGradient>
    </defs>
  );
}

export function HolidayGarland({ now }: { now?: Date }) {
  const sidePoints = useMemo(sidePath, []);
  const topPoints = useMemo(topPath, []);
  const side = useMemo(() => needles(sidePoints, 7, 13), [sidePoints]);
  const top = useMemo(() => needles(topPoints, 11, 11), [topPoints]);
  const sideBase = sidePoints.map((point, index) => `${index ? "L" : "M"}${point.x.toFixed(1)} ${point.y.toFixed(1)}`).join(" ");
  const topBase = topPoints.map((point, index) => `${index ? "L" : "M"}${point.x.toFixed(1)} ${point.y.toFixed(1)}`).join(" ");
  // Frutinhas vermelhas espalhadas pelo festão (a cada ~14 pontos).
  const sideBerries = sidePoints.filter((_, index) => index % 14 === 7);
  const topBerries = topPoints.filter((_, index) => index % 12 === 6);
  const active = isHolidaySeason(now);

  // Marca o body para o ajuste da faixa do topo no celular; sai junto com a guirlanda.
  useEffect(() => {
    if (!active) return;
    document.body.classList.add("has-garland");
    return () => document.body.classList.remove("has-garland");
  }, [active]);

  if (!active) return null;

  return (
    <div className="xg" aria-hidden="true" data-testid="holiday-garland">
      <svg className="xg-top" viewBox="0 0 260 50" focusable="false">
        <Gradients id="xgt" />
        <path d={topBase} fill="none" stroke="#173d22" strokeWidth={9} strokeLinecap="round" />
        {top.map((line, index) => (
          <line key={index} {...line} stroke={line.color} strokeWidth={line.width} strokeLinecap="round" />
        ))}
        {topBerries.map((point) => (
          <g key={point.x}>
            <circle cx={point.x - 2} cy={point.y - 3} r={2.4} fill="#c0392b" />
            <circle cx={point.x + 2} cy={point.y - 1} r={2.2} fill="#a8281f" />
          </g>
        ))}
        {TOP_BALLS.map((ball) => (
          <Bauble key={ball.x} ball={ball} id="xgt" />
        ))}
      </svg>
      <svg className="xg-side" viewBox="0 0 80 600" focusable="false">
        <Gradients id="xgs" />
        <path d={sideBase} fill="none" stroke="#173d22" strokeWidth={10} strokeLinecap="round" />
        {side.map((line, index) => (
          <line key={index} {...line} stroke={line.color} strokeWidth={line.width} strokeLinecap="round" />
        ))}
        {sideBerries.map((point) => (
          <g key={point.y}>
            <circle cx={point.x + 3} cy={point.y - 2} r={2.6} fill="#c0392b" />
            <circle cx={point.x - 1} cy={point.y + 2} r={2.4} fill="#a8281f" />
          </g>
        ))}
        {SIDE_BALLS.map((ball) => (
          <Bauble key={ball.y} ball={ball} id="xgs" />
        ))}
        {/* laço vermelho no canto */}
        <g className="xg-bow" transform="translate(-4 -4) scale(1.35)">
          <path d="M18 18 C 4 4, -2 22, 10 26 C 14 27, 17 22, 18 18 Z" fill="#b3261e" />
          <path d="M18 18 C 30 2, 40 16, 30 24 C 26 27, 21 23, 18 18 Z" fill="#c0392b" />
          <path d="M17 20 L 10 40 L 15 37 L 18 42 L 19 21 Z" fill="#9e1f18" />
          <path d="M19 20 L 27 38 L 22 36 L 20 41 L 18 21 Z" fill="#b3261e" />
          <circle cx={18} cy={19} r={4} fill="#8f1b15" />
        </g>
      </svg>
    </div>
  );
}
