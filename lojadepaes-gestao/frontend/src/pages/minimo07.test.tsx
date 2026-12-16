import { describe, expect, it } from "vitest";
import { paraBase } from "./Ingredientes";

describe("RECIPO-07 · mínimo na unidade base, sem perder precisão", () => {
  it("converte kg e L para g e ml deslocando a vírgula", () => {
    expect(paraBase("2,5", 1000)).toBe("2500");
    expect(paraBase("0,0125", 1000)).toBe("12.5");
    expect(paraBase("25", 1000)).toBe("25000");
    expect(paraBase("1.250,5", 1000)).toBe("1250500");
    expect(paraBase("490", 1)).toBe("490");
    expect(paraBase("0,5", 1)).toBe("0.5");
  });
  it("recusa o que não é número", () => {
    expect(paraBase("", 1000)).toBeNull();
    expect(paraBase("2,5 kg", 1000)).toBeNull();
    expect(paraBase("-1", 1)).toBeNull();
  });
});
