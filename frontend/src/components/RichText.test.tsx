import { render } from "@testing-library/react";

import { RichText } from "./RichText";

describe("RichText", () => {
  it("renders bold, italic and lists, and never HTML", () => {
    const { container } = render(
      <RichText text={"**Total:** ₹343\n*Spice level: 4*\n- one\n- two\n<img src=x onerror=alert(1)>"} />,
    );
    expect(container.querySelector("strong")?.textContent).toBe("Total:");
    expect(container.querySelector("em")?.textContent).toBe("Spice level: 4");
    expect(container.querySelectorAll("li")).toHaveLength(2);
    expect(container.querySelector("img")).toBeNull();
    expect(container.textContent).toContain("<img src=x onerror=alert(1)>");
  });
});
