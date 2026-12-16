import OpenSeadragon from "openseadragon";
import type { Block, Card } from "./data";

// A block on the image: marked when it matches the query (data-hit), stronger
// while its text is hovered (data-focus). Focus wins over hit.
const OCR_BOX =
  "rounded-xs border border-transparent transition-[background] duration-150 " +
  "data-hit:not-data-focus:border-hit-line data-hit:not-data-focus:bg-hit data-focus:border-accent data-focus:bg-focus";

/** Deep-zoom viewer on KB's IIIF Image API, with OCR blocks as overlays. */
export class CardViewer {
  private osd: OpenSeadragon.Viewer;
  private pending: { card: Card; hits: Set<number> } | null = null;

  constructor(el: HTMLElement) {
    this.osd = OpenSeadragon({
      element: el,
      prefixUrl: "https://cdn.jsdelivr.net/npm/openseadragon@6.1.1/build/openseadragon/images/",
      showNavigationControl: true,
      showFullPageControl: true,
      showHomeControl: true,
      showZoomControl: true,
      navigationControlAnchor: OpenSeadragon.ControlAnchor.TOP_RIGHT,
      gestureSettingsMouse: { clickToZoom: false },
      visibilityRatio: 0.8,
      crossOriginPolicy: "Anonymous",
    });
    this.osd.addHandler("open", () => this.drawOverlays());
  }

  show(card: Card, hits: Set<number>): void {
    this.pending = { card, hits };
    this.osd.open({ tileSource: `${card.iiif}/info.json` });
  }

  /** Emphasise one block (e.g. when hovering its text). */
  focus(index: number | null): void {
    for (const el of this.osd.element.querySelectorAll<HTMLElement>("[data-i]")) {
      el.toggleAttribute("data-focus", Number(el.dataset.i) === index);
    }
  }

  private drawOverlays(): void {
    this.osd.clearOverlays();
    if (!this.pending) return;
    const { card, hits } = this.pending;
    const aspect = card.height / card.width;
    (card.blocks ?? []).forEach((b: Block, i) => {
      const [x0, y0, x1, y1] = b;
      if (x0 == null || y0 == null || x1 == null || y1 == null) return;
      const el = document.createElement("div");
      el.className = OCR_BOX;
      el.toggleAttribute("data-hit", hits.has(i));
      el.dataset.i = String(i);
      el.title = b[4];
      // OSD viewport coordinates: x in [0,1], y in [0, height/width].
      const rect = new OpenSeadragon.Rect(x0 / 1000, (y0 / 1000) * aspect, (x1 - x0) / 1000, ((y1 - y0) / 1000) * aspect);
      this.osd.addOverlay({ element: el, location: rect });
    });
  }

  destroy(): void {
    this.osd.destroy();
  }
}
