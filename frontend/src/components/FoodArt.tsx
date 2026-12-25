/**
 * Twiggy's own food drawings, as SVG: no photos, and nothing to load. A dish is matched by its
 * name first ("Medu Vada" is not a dosa), then by its restaurant's cuisine.
 */
import type { ReactNode } from "react";

const Steam = () => (
  <path className="steam" d="M42 22q-5-6 0-12M60 18q-5-6 0-12M78 22q-5-6 0-12" stroke="#fff" strokeWidth="4" fill="none" strokeLinecap="round" opacity=".85" />
);
const Bowl = ({ color, rim, children, steam = true }: { color: string; rim: string; children?: ReactNode; steam?: boolean }) => (
  <>
    {steam && <Steam />}
    {children}
    <path d="M12 56h96c0 28-18 46-48 46S12 84 12 56z" fill={color} />
    <path d="M12 56h96c0 5-.6 9-1.600 13H13.600C12.600 65 12 61 12 56z" fill={rim} />
    <path d="M32 82q28 12 56 0" stroke="#fff" strokeWidth="3" fill="none" opacity=".4" strokeLinecap="round" />
  </>
);
const Plate = ({ color, inner, children }: { color: string; inner: string; children: ReactNode }) => (
  <>
    <ellipse cx="60" cy="84" rx="54" ry="19" fill={color} />
    <ellipse cx="60" cy="81" rx="47" ry="14.500" fill={inner} />
    {children}
  </>
);
const Leaf = ({ x, y }: { x: number; y: number }) => <path d={`M${x} ${y}q-7-8 2-12 7 7-2 12z`} fill="#3f9b52" />;
const Dip = ({ x, y, color }: { x: number; y: number; color: string }) => (
  <>
    <circle cx={x} cy={y} r="11" fill="#fff" />
    <circle cx={x} cy={y} r="7.500" fill={color} />
  </>
);
const LEAF = { color: "#2f8a57", inner: "#4aa86f" };
const STEEL = { color: "#a9b4bd", inner: "#dfe6ea" };
const VIOLET = { color: "#5b4bb5", inner: "#8778dd" };
const dots = (points: [number, number][], r: number, fill: string) =>
  points.map(([x, y]) => <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill={fill} />);

const riceHeap = (fill: string, bits: [string, [number, number][]][]) => (
  <>
    <path d="M18 58Q30 24 60 24t42 34z" fill={fill} />
    <path d="M34 48l6-3M48 36l6 3M64 34l6-2M78 46l6 3M58 48l6-3M44 54l5 2M72 55l6-2" stroke="#fff" strokeWidth="2.600" strokeLinecap="round" opacity=".75" />
    {bits.map(([color, points]) => (
      <g key={color}>{dots(points, 4, color)}</g>
    ))}
  </>
);
const gravy = (fill: string, bits: ReactNode) => (
  <>
    <ellipse cx="60" cy="56" rx="47" ry="15" fill={fill} />
    {bits}
    <path d="M52 62q9 5 17 0" stroke="#fff" strokeWidth="3" fill="none" strokeLinecap="round" opacity=".9" />
  </>
);
const cubes = (fill: string) =>
  [[32, 45], [58, 41], [78, 50]].map(([x, y]) => <rect key={x} x={x} y={y} width="16" height="12" rx="4" fill={fill} />);
const chunks = (fill: string) =>
  [[38, 51], [60, 46], [82, 52]].map(([x, y]) => <ellipse key={x} cx={x} cy={y} rx="11" ry="8" fill={fill} />);
const bun = (x: number, y: number, filling: string) => (
  <g key={x}>
    <path d={`M${x - 21} ${y}q0-19 21-19t21 19z`} fill="#e9a13b" />
    <path d={`M${x - 13} ${y - 10}q5-5 11-5`} stroke="#ffd79a" strokeWidth="3.500" fill="none" strokeLinecap="round" />
    <rect x={x - 22} y={y - 1} width="44" height="8" rx="4" fill={filling} />
    <path d={`M${x - 21} ${y + 7}h42q0 9-8 9h-26q-8 0-8-9z`} fill="#d98a2b" />
  </g>
);

const DRAWINGS = {
  dosa: (
    <Plate {...LEAF}>
      <path d="M14 68Q54 26 104 54q7 9-2 17Q58 52 24 84q-12-4-10-16z" fill="#e8952a" />
      <path d="M20 70Q56 36 100 58" stroke="#ffcf73" strokeWidth="7" fill="none" strokeLinecap="round" />
      <Dip x={58} y={88} color="#d9480f" />
      <Dip x={84} y={85} color="#e8f3d2" />
    </Plate>
  ),
  vada: (
    <Plate {...LEAF}>
      {[[40, 66], [74, 70], [57, 46]].map(([x, y]) => (
        <g key={x}>
          <ellipse cx={x} cy={y} rx="20" ry="16" fill="#c9761d" />
          <ellipse cx={x} cy={y - 3} rx="17" ry="12" fill="#e9a13b" />
          <ellipse cx={x} cy={y - 3} rx="5.500" ry="4" fill="#8a4a12" />
          <path d={`M${x - 11} ${y - 7}q4-5 9-5`} stroke="#ffd79a" strokeWidth="3" fill="none" strokeLinecap="round" />
        </g>
      ))}
      <Dip x={95} y={86} color="#e8f3d2" />
    </Plate>
  ),
  idli: (
    <Plate {...LEAF}>
      {[[38, 70], [72, 72], [55, 54]].map(([x, y]) => (
        <g key={x}>
          <ellipse cx={x} cy={y + 3} rx="20" ry="12" fill="#e2d8c4" />
          <ellipse cx={x} cy={y} rx="20" ry="12" fill="#fffaf0" />
        </g>
      ))}
      <Dip x={94} y={84} color="#d9480f" />
    </Plate>
  ),
  biryani: (
    <Bowl color="#b45309" rim="#7c3606">
      {riceHeap("#ffc94d", [["#a4430f", [[42, 44], [74, 42], [60, 30]]], ["#3f9b52", [[52, 50], [84, 53], [34, 54]]]])}
    </Bowl>
  ),
  rice: (
    <Bowl color="#1f6b45" rim="#124a2e">
      {riceHeap("#fff0c2", [["#e8590c", [[42, 46], [76, 48]]], ["#3f9b52", [[58, 42], [86, 54], [32, 54]]]])}
    </Bowl>
  ),
  noodles: (
    <Bowl color="#c92a2a" rim="#8f1d1d">
      <path d="M18 58q6-26 20-10 8-22 22-6 10-18 22 4 14-10 20 12z" fill="#ffd76a" />
      <path d="M28 54q8-16 16 0M50 52q9-18 18 0M74 54q8-14 16 0" stroke="#e39a1f" strokeWidth="3.500" fill="none" />
      <path d="M70 48L104 10M78 50l34-34" stroke="#7a3b12" strokeWidth="4.500" strokeLinecap="round" />
      {dots([[44, 46], [64, 50]], 4.500, "#3f9b52")}
    </Bowl>
  ),
  chilli: (
    <Bowl color="#c92a2a" rim="#8f1d1d">
      {gravy("#7d1f12", <>{chunks("#d9480f")}{dots([[49, 46], [72, 58]], 4.500, "#3f9b52")}</>)}
    </Bowl>
  ),
  curry: (
    <Bowl color="#b45309" rim="#7c3606">
      {gravy("#f08c1d", <>{cubes("#fff3d6")}<Leaf x={55} y={44} /></>)}
    </Bowl>
  ),
  meat: (
    <Bowl color="#8f1d12" rim="#64110a">
      {gravy("#c2410c", <>{chunks("#8a3b12")}<Leaf x={50} y={44} /></>)}
    </Bowl>
  ),
  dal: (
    <Bowl color="#5d4037" rim="#3e2a24">
      {gravy("#6b2f1a", <>{dots([[34, 54], [46, 50], [76, 50], [88, 56]], 4, "#a65a35")}<Leaf x={62} y={48} /></>)}
    </Bowl>
  ),
  bread: (
    <Plate {...STEEL}>
      <ellipse cx="54" cy="72" rx="38" ry="15" fill="#c98028" />
      <ellipse cx="54" cy="66" rx="38" ry="15" fill="#e9b061" />
      <ellipse cx="54" cy="60" rx="38" ry="15" fill="#f4c983" />
      {dots([[38, 58], [54, 64], [70, 57], [56, 54]], 3.500, "#b8701f")}
      <Dip x={95} y={84} color="#f08c1d" />
    </Plate>
  ),
  bhature: (
    <Plate {...STEEL}>
      <path d="M8 74q2-40 34-40t34 40q-34 12-68 0z" fill="#eeb04a" />
      <path d="M20 56q6-13 19-14" stroke="#ffe1a3" strokeWidth="5" fill="none" strokeLinecap="round" />
      <ellipse cx="86" cy="76" rx="25" ry="14" fill="#7c3606" />
      <ellipse cx="86" cy="73" rx="22" ry="11" fill="#c2701c" />
      {dots([[78, 72], [88, 76], [94, 70], [84, 67]], 4, "#f2c46d")}
    </Plate>
  ),
  puri: (
    <Plate {...VIOLET}>
      {[[36, 64], [84, 64], [60, 74], [60, 46]].map(([x, y]) => (
        <g key={`${x}-${y}`}>
          <circle cx={x} cy={y} r="18" fill="#e9a13b" />
          <ellipse cx={x} cy={y - 8} rx="11" ry="6" fill="#7a3b12" />
          <circle cx={x - 4} cy={y - 9} r="3" fill="#7ccf6a" />
          <circle cx={x + 4} cy={y - 8} r="3" fill="#ffd76a" />
          <path d={`M${x - 12} ${y + 5}q4 8 12 8`} stroke="#ffd08a" strokeWidth="3" fill="none" strokeLinecap="round" />
        </g>
      ))}
    </Plate>
  ),
  chaat: (
    <Bowl color="#5b4bb5" rim="#43359a" steam={false}>
      <path d="M18 58q10-32 42-32t42 32z" fill="#eebb55" />
      {dots([[40, 46], [62, 36], [80, 48]], 5, "#d9480f")}
      {dots([[52, 50], [70, 52], [48, 36]], 4.500, "#4aa84f")}
      {dots([[58, 44], [74, 40], [34, 54], [90, 56]], 3.500, "#fff6dd")}
    </Bowl>
  ),
  bun: (
    <Plate {...VIOLET}>
      {bun(38, 66, "#d9480f")}
      {bun(81, 70, "#d9480f")}
      {dots([[28, 70], [46, 70], [72, 74], [90, 74]], 3, "#7ccf6a")}
    </Plate>
  ),
  roll: (
    <Plate {...VIOLET}>
      <path d="M20 72L82 34q14 0 16 15L38 88q-16-1-18-16z" fill="#eeb04a" />
      <path d="M82 34q14 0 16 15-13 8-20-2-3-8 4-13z" fill="#a4430f" />
      {dots([[86, 42], [92, 48]], 3.500, "#7ccf6a")}
      <path d="M20 72l27-17q12 6 13 19L38 88q-16-1-18-16z" fill="#fff" />
      <path d="M31 67q11 5 13 17" stroke="#c2410c" strokeWidth="4" fill="none" />
    </Plate>
  ),
  salad: (
    <Bowl color="#e8590c" rim="#b4420a" steam={false}>
      <path d="M16 58q2-20 18-17 5-18 22-10 14-14 27 3 18-1 21 24z" fill="#58b14c" />
      <path d="M30 56q4-12 14-12M62 54q2-14 14-15" stroke="#2f8a3d" strokeWidth="3.500" fill="none" strokeLinecap="round" />
      {dots([[52, 44], [88, 50]], 7, "#e03131")}
      {dots([[70, 52], [38, 52]], 5, "#ffd43b")}
    </Bowl>
  ),
  jamun: (
    <Bowl color="#d6336c" rim="#a01f4e">
      <circle cx="38" cy="50" r="16" fill="#8a3b12" />
      <circle cx="82" cy="50" r="16" fill="#8a3b12" />
      <circle cx="60" cy="42" r="17" fill="#a44a17" />
      <path d="M52 34q6-6 13-3M31 43q4-5 9-4M75 43q4-5 9-4" stroke="#f0b27a" strokeWidth="3.500" fill="none" strokeLinecap="round" />
      <path d="M57 27l6 3-5 4zM78 36l5 3-5 3z" fill="#69b34c" />
    </Bowl>
  ),
  rasmalai: (
    <Bowl color="#d6336c" rim="#a01f4e" steam={false}>
      {gravy("#fff3cf", <>{chunks("#ffe08a")}{dots([[38, 49], [60, 44], [82, 50]], 3, "#69b34c")}</>)}
    </Bowl>
  ),
  custard: (
    <Bowl color="#d6336c" rim="#a01f4e" steam={false}>
      <path d="M16 58q8-26 44-26t44 26z" fill="#ffe08a" />
      {dots([[42, 46], [78, 46]], 6, "#e03131")}
      {dots([[60, 40], [90, 55]], 5.500, "#7b2fa0")}
      {dots([[56, 53], [32, 54]], 5.500, "#74b816")}
    </Bowl>
  ),
  brownie: (
    <Plate color="#d6336c" inner="#f7a8c4">
      <path d="M24 58l36-14 36 14v20L60 92 24 78z" fill="#4a2417" />
      <path d="M24 58l36-14 36 14-36 14z" fill="#7a4028" />
      <path d="M40 56q10 9 20 1t20 0" stroke="#fff0dc" strokeWidth="4.500" fill="none" strokeLinecap="round" />
      <circle cx="60" cy="41" r="8" fill="#e03131" />
    </Plate>
  ),
  chikki: (
    <Plate color="#d6336c" inner="#f7a8c4">
      {[[22, 56, "#c9761d"], [56, 60, "#b5651d"], [40, 38, "#dc8f2f"]].map(([x, y, fill]) => (
        <g key={x}>
          <rect x={x} y={y} width="42" height="24" rx="5" fill={String(fill)} />
          {dots([[Number(x) + 11, Number(y) + 9], [Number(x) + 24, Number(y) + 15], [Number(x) + 33, Number(y) + 8]], 4, "#f7d9a0")}
        </g>
      ))}
    </Plate>
  ),
  fish: (
    <Plate color="#1c7c9c" inner="#8fd3e6">
      <path d="M16 66q34-34 68 0-34 32-68 0z" fill="#e8952a" />
      <path d="M80 66l24-16v32z" fill="#c9761d" />
      <circle cx="32" cy="62" r="3.500" fill="#3b1a08" />
      <path d="M46 54q7 12 0 24M59 53q7 13 0 26" stroke="#b8621a" strokeWidth="3.500" fill="none" strokeLinecap="round" />
      <path d="M86 92a10 10 0 0120 0z" fill="#ffd43b" />
    </Plate>
  ),
  prawn: (
    <Bowl color="#1c7c9c" rim="#115a73">
      <path d="M34 54q-8-30 22-34 26-2 28 22" stroke="#f76707" strokeWidth="15" fill="none" strokeLinecap="round" />
      <path d="M36 42l12 3M43 29l9 8M58 22l2 11M73 27l-7 8" stroke="#ffc9a3" strokeWidth="3.500" strokeLinecap="round" />
      <path d="M84 42l12-5M84 42l12 6" stroke="#f76707" strokeWidth="5" strokeLinecap="round" />
      <ellipse cx="60" cy="57" rx="47" ry="10" fill="#ff922b" />
    </Bowl>
  ),
  crab: (
    <Bowl color="#1c7c9c" rim="#115a73">
      <path d="M30 46q-14-8-8-22l9 9 5-10q8 13-2 22zM90 46q14-8 8-22l-9 9-5-10q-8 13 2 22z" fill="#e8590c" />
      <ellipse cx="60" cy="48" rx="31" ry="18" fill="#f76707" />
      {dots([[51, 38], [69, 38]], 4.500, "#fff")}
      {dots([[51, 38], [69, 38]], 2.200, "#3b1a08")}
      <ellipse cx="60" cy="58" rx="47" ry="9" fill="#ff922b" />
    </Bowl>
  ),
  thali: (
    <Plate {...STEEL}>
      <ellipse cx="60" cy="72" rx="52" ry="26" fill="#cfd8dd" />
      <ellipse cx="60" cy="70" rx="46" ry="21" fill="#eef2f4" />
      <ellipse cx="60" cy="76" rx="18" ry="9" fill="#fff6dd" />
      <Dip x={34} y={66} color="#f08c1d" />
      <Dip x={60} y={58} color="#58b14c" />
      <Dip x={86} y={66} color="#d9480f" />
    </Plate>
  ),
  plate: (
    <Plate {...STEEL}>
      <ellipse cx="60" cy="68" rx="40" ry="20" fill="#fff" />
      <ellipse cx="60" cy="66" rx="26" ry="12" fill="#ffd9a8" />
      <Leaf x={60} y={66} />
    </Plate>
  ),
} satisfies Record<string, ReactNode>;
export type Drawing = keyof typeof DRAWINGS;

/** First match wins, so the more exact names come first. */
const BY_NAME: [RegExp, Drawing][] = [
  [/\bidli\b/i, "idli"],
  [/dosa|uttapam/i, "dosa"],
  [/vada pav|pav bhaji|dabeli|burger|\bpav\b/i, "bun"],
  [/\bvada\b/i, "vada"],
  [/biryani/i, "biryani"],
  [/noodle/i, "noodles"],
  [/chilli paneer|manchurian|kung pao/i, "chilli"],
  [/thali/i, "thali"],
  [/grilled chicken bowl|salad/i, "salad"],
  [/chaat|bhel/i, "chaat"],
  [/\brice\b|khichdi|upma|pulao/i, "rice"],
  [/bhature/i, "bhature"],
  [/paratha|naan|roti/i, "bread"],
  [/\broll\b/i, "roll"],
  [/puri\b/i, "puri"],
  [/\bdal\b/i, "dal"],
  [/crab/i, "crab"],
  [/prawn|shrimp/i, "prawn"],
  [/fish/i, "fish"],
  [/gulab jamun/i, "jamun"],
  [/rasmalai/i, "rasmalai"],
  [/custard/i, "custard"],
  [/brownie|cake/i, "brownie"],
  [/chikki/i, "chikki"],
  [/chicken|mutton|rogan/i, "meat"],
  [/paneer|masala|curry/i, "curry"],
];
const BY_CUISINE: Record<string, Drawing> = {
  biryani: "biryani", "south indian": "dosa", chinese: "noodles", "street food": "puri",
  healthy: "salad", desserts: "jamun", "north indian": "curry", seafood: "prawn",
}; // prettier-ignore

export function drawingFor(name: string | null, cuisine: string | null): Drawing {
  return BY_NAME.find(([pattern]) => name && pattern.test(name))?.[1] ?? BY_CUISINE[cuisine?.toLowerCase() ?? ""] ?? "plate";
}

export function FoodArt({ name = null, cuisine = null }: { name?: string | null; cuisine?: string | null }) {
  const drawing = drawingFor(name, cuisine);
  return (
    <svg className="food-art" viewBox="0 0 120 110" aria-hidden="true" data-art={drawing}>
      {DRAWINGS[drawing]}
    </svg>
  );
}

/** The banners' pictures. */
export function LampArt() {
  return (
    <svg className="banner-art" viewBox="0 0 200 180" aria-hidden="true">
      <path d="M74 122q-22-60 40-66 40-4 34-34 30 46-14 66-26 12-20 34z" fill="#fff" opacity=".22" />
      <path d="M150 128q26-2 34-26 6 40-40 46z" fill="#d98e00" />
      <path d="M38 130q-26-10-24 14 4 16 34 10" stroke="#f2a900" strokeWidth="9" fill="none" />
      <path d="M34 126q58-22 120 0-6 38-60 38t-60-38z" fill="#f2a900" />
      <path d="M50 130q40-13 78-3" stroke="#ffd872" strokeWidth="6" fill="none" strokeLinecap="round" />
      <path d="M70 162h48l10 12H60z" fill="#d98e00" />
      <rect x="92" y="30" width="30" height="50" rx="15" fill="#fff" />
      <path d="M82 62q0 28 25 28t25-28M107 90v14" stroke="#fff" strokeWidth="7" fill="none" strokeLinecap="round" />
      <path d="M160 30l4 10 10 4-10 4-4 10-4-10-10-4 10-4zM58 60l3 7 7 3-7 3-3 7-3-7-7-3 7-3z" fill="#ffd45e" />
    </svg>
  );
}
export function ShieldArt() {
  return (
    <svg className="banner-art" viewBox="0 0 200 180" aria-hidden="true">
      <ellipse cx="100" cy="162" rx="70" ry="10" fill="#000" opacity=".15" />
      <path d="M100 14l64 22v48q0 52-64 78-64-26-64-78V36z" fill="#ffd45e" />
      <path d="M100 28l50 17v39q0 42-50 63-50-21-50-63V45z" fill="#fff8e6" />
      <path d="M72 86l20 21 38-42" stroke="#1f6b45" strokeWidth="14" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      <path d="M168 104q-4-34 26-40 6 34-26 40z" fill="#8fd16a" />
    </svg>
  );
}
export function CoinsArt() {
  return (
    <svg className="banner-art" viewBox="0 0 200 180" aria-hidden="true">
      {[150, 130, 110, 90].map((y) => (
        <g key={y}>
          <path d={`M62 ${y}v14q0 14 46 14t46-14v-14z`} fill="#c98a00" />
          <ellipse cx="108" cy={y} rx="46" ry="14" fill="#ffd45e" />
        </g>
      ))}
      <circle cx="58" cy="70" r="34" fill="#ffd45e" stroke="#c98a00" strokeWidth="6" />
      <path d="M46 54h26M46 64h26M50 54q16 0 16 10t-16 10l16 16" stroke="#7c3606" strokeWidth="5" fill="none" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}
export function MoonArt() {
  return (
    <svg className="banner-art" viewBox="0 0 200 180" aria-hidden="true">
      <path d="M126 18a62 62 0 1046 88 52 52 0 01-46-88z" fill="#ffd45e" />
      <path d="M46 44l4 10 10 4-10 4-4 10-4-10-10-4 10-4zM170 34l3 8 8 3-8 3-3 8-3-8-8-3 8-3z" fill="#fff" />
      <path d="M30 128h92c0 26-18 40-46 40s-46-14-46-40z" fill="#e8590c" />
      <path d="M60 118q-5-8 0-16M78 116q-5-8 0-16M96 118q-5-8 0-16" stroke="#fff" strokeWidth="5" fill="none" strokeLinecap="round" />
    </svg>
  );
}
