/** Deixa uma ação assíncrona rodar por vez; chamadas durante a execução (mesmo no mesmo tick) são ignoradas. */
export function createSingleFlight() {
  let running = false;
  return async function run<T>(action: () => Promise<T>): Promise<T | undefined> {
    if (running) return undefined;
    running = true;
    try {
      return await action();
    } finally {
      running = false;
    }
  };
}
