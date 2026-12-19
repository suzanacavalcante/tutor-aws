/** Enter envia; Shift+Enter quebra linha; Enter que confirma composição (IME) não envia. */
export function isSubmitKey(event: { key: string; shiftKey: boolean; isComposing: boolean }): boolean {
  return event.key === "Enter" && !event.shiftKey && !event.isComposing;
}
