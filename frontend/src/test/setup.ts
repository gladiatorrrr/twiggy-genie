import "@testing-library/jest-dom/vitest";

// jsdom lacks these browser APIs; the chat page uses them to follow new messages.
class NoopResizeObserver {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver ??= NoopResizeObserver as unknown as typeof ResizeObserver;
Element.prototype.scrollIntoView ??= function scrollIntoView() {};
