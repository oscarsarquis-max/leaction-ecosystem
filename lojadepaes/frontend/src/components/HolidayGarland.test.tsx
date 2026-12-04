import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { HolidayGarland, isHolidaySeason } from "./HolidayGarland";

describe("guirlanda de Natal", () => {
  it("vale de 20/11 a 06/01 e some sozinha depois do Dia de Reis", () => {
    expect(isHolidaySeason(new Date(2026, 10, 19))).toBe(false);
    expect(isHolidaySeason(new Date(2026, 10, 20))).toBe(true);
    expect(isHolidaySeason(new Date(2026, 11, 1))).toBe(true);
    expect(isHolidaySeason(new Date(2026, 11, 31))).toBe(true);
    expect(isHolidaySeason(new Date(2027, 0, 6))).toBe(true);
    expect(isHolidaySeason(new Date(2027, 0, 7))).toBe(false);
    expect(isHolidaySeason(new Date(2027, 5, 1))).toBe(false);
  });

  it("na temporada: decoração escondida de leitores de tela e marca a página", () => {
    const { unmount } = render(<HolidayGarland now={new Date(2026, 11, 10)} />);
    const garland = screen.getByTestId("holiday-garland");
    expect(garland).toHaveAttribute("aria-hidden", "true");
    expect(document.body).toHaveClass("has-garland");
    unmount();
    expect(document.body).not.toHaveClass("has-garland");
  });

  it("fora da temporada: não desenha nada", () => {
    render(<HolidayGarland now={new Date(2027, 0, 10)} />);
    expect(screen.queryByTestId("holiday-garland")).toBeNull();
    expect(document.body).not.toHaveClass("has-garland");
  });
});
