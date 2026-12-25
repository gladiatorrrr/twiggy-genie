import { useEffect, useRef, useState, type ReactNode } from "react";
import { Pause, Play } from "lucide-react";

export interface Banner {
  key: string;
  title: string;
  text: string;
  action: string;
  art: ReactNode;
  onAction: () => void;
}

const EVERY = 6000;
const calm = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;

/**
 * The home screen's banners: swipe, dots, and a slow turn by themselves. They stop for the pointer
 * and keyboard focus, for good once touched, and never start when the user prefers less motion.
 */
export function Banners({ banners }: { banners: Banner[] }) {
  const track = useRef<HTMLDivElement>(null);
  const [current, setCurrent] = useState(0);
  const [playing, setPlaying] = useState(() => !calm());
  const [held, setHeld] = useState(false);
  const count = banners.length;

  const show = (index: number) => {
    const box = track.current;
    const slide = box?.children[index] as HTMLElement | undefined;
    setCurrent(index);
    if (box && slide) box.scrollTo?.({ left: slide.offsetLeft - box.offsetLeft, behavior: calm() ? "auto" : "smooth" });
  };

  useEffect(() => {
    if (!playing || held || count < 2) return;
    const timer = setTimeout(() => show((current + 1) % count), EVERY);
    return () => clearTimeout(timer);
  });

  const onScroll = () => {
    const box = track.current;
    if (!box) return;
    const slides = Array.from(box.children) as HTMLElement[];
    const atEnd = box.scrollLeft + box.clientWidth >= box.scrollWidth - 4;
    const distance = (slide: HTMLElement) => Math.abs(slide.offsetLeft - box.offsetLeft - box.scrollLeft);
    const nearest = slides.reduce((best, slide, i) => (distance(slide) < distance(slides[best]) ? i : best), 0);
    setCurrent((now) => (atEnd && now >= nearest ? now : nearest)); // the last ones may fit side by side
  };

  return (
    <section
      className="banners"
      aria-roledescription="carousel"
      aria-label="Ideas"
      onMouseEnter={() => setHeld(true)}
      onMouseLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      onTouchStart={() => setPlaying(false)}
    >
      <div className="banner-track" ref={track} onScroll={onScroll}>
        {banners.map((banner, i) => (
          <div key={banner.key} className={`banner banner-${banner.key}`} role="group" aria-roledescription="slide" aria-label={`${i + 1} of ${count}`}>
            <h2>{banner.title}</h2>
            <p>{banner.text}</p>
            <button type="button" className="button banner-button tap" onClick={banner.onAction}>
              {banner.action}
            </button>
            {banner.art}
          </div>
        ))}
      </div>
      {count > 1 && (
        <div className="banner-dots">
          {banners.map((banner, i) => (
            <button
              key={banner.key}
              type="button"
              className="banner-dot"
              aria-label={`Show idea ${i + 1} of ${count}`}
              aria-current={i === current}
              onClick={() => (setPlaying(false), show(i))}
            >
              <i />
            </button>
          ))}
          <button type="button" className="banner-play" aria-label={playing ? "Stop moving ideas" : "Move ideas automatically"} onClick={() => setPlaying(!playing)}>
            {playing ? <Pause size={13} aria-hidden="true" /> : <Play size={13} aria-hidden="true" />}
          </button>
        </div>
      )}
    </section>
  );
}
