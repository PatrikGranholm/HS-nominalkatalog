/** The Google Form for reporting errors (see docs/rattelser.md). Fill in from
 * the form's "pre-filled link": its address up to "viewform", and the entry
 * ids of the questions "Kort" and "Så här visas det nu". Empty: no link. */
export const CORRECTION_FORM = {
  url: "https://docs.google.com/forms/d/e/1FAIpQLSeFf-HR6xv81vVchB5ukY1_fFANgAuFtcN8vUkEgemTU0oU3A/viewform",
  card: "entry.631807283", // "Kort"
  shown: "entry.1594039302", // "Så här visas det nu"
};

/** The form for a card, with its id and, when it has just one, its shelfmark. */
export function correctionLink(cardId: string, shelfmarks: string[] | undefined): string | null {
  const { url, card, shown } = CORRECTION_FORM;
  if (!url || !card) return null;
  const q = new URLSearchParams({ usp: "pp_url", [card]: cardId });
  if (shown && shelfmarks?.length === 1) q.set(shown, shelfmarks[0]);
  return `${url}?${q}`;
}
