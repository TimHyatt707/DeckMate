import { RefObject, useLayoutEffect } from "react";

export function usePanelSpace(panel: RefObject<HTMLDivElement | null>, visible: boolean, expanded: boolean) {
  useLayoutEffect(() => {
    const element = panel.current;
    const view = element?.ownerDocument.defaultView;
    if (!visible || !element || !view) return;

    const bounds: HTMLElement[] = [];
    for (let parent = element.parentElement; parent; parent = parent.parentElement) {
      if (/^(auto|scroll|hidden|clip)$/.test(view.getComputedStyle(parent).overflowY)) bounds.push(parent);
    }

    let frame = 0;
    const resize = () => {
      // Ignore clipping wrappers whose height is determined by DeckMate itself.
      const priorHeight = element.style.height;
      element.style.height = "0px";
      const area = element.getBoundingClientRect();
      const viewport = view.visualViewport;
      let bottom = viewport ? viewport.offsetTop + viewport.height : view.innerHeight;
      for (const parent of bounds) {
        const rect = parent.getBoundingClientRect();
        if (rect.bottom - area.top > 32) bottom = Math.min(bottom, rect.bottom);
      }
      const scale = element.offsetWidth ? area.width / element.offsetWidth : 1;
      element.style.height = priorHeight;
      if (!area.width || scale <= 0) return;
      // Decky's surrounding view adds bottom padding beyond the plugin content.
      const room = Math.floor((bottom - area.top) / scale) - (expanded ? 0 : 22);
      const height = `${Math.max(0, room)}px`;
      if (element.style.getPropertyValue("--dm-panel-height") !== height) {
        element.style.setProperty("--dm-panel-height", height);
      }
    };
    const schedule = () => {
      view.cancelAnimationFrame(frame);
      frame = view.requestAnimationFrame(resize);
    };
    const observer = new ResizeObserver(resize);
    bounds.forEach((parent) => observer.observe(parent));
    view.addEventListener("resize", schedule);
    view.visualViewport?.addEventListener("resize", schedule);
    resize();
    return () => {
      observer.disconnect();
      view.cancelAnimationFrame(frame);
      view.removeEventListener("resize", schedule);
      view.visualViewport?.removeEventListener("resize", schedule);
    };
  }, [panel, visible, expanded]);
}
