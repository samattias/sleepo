// Is a message written in a language other than English, and which? (Sam, 1 Dec 2026: a Translate to English button on
// emails "in a non-English language".) A guess made here in code, with no model and nothing sent, so the button costs
// nothing until it is clicked: letters of another script (Japanese, Chinese, Korean, Cyrillic, Greek, Arabic, Hebrew,
// Thai) make up a good part of the text, or the commonest short words of a European language outnumber the English ones.
// Links and addresses are left out first; one-letter words are not counted ("e.g." is not Italian). A wrong guess is
// cheap: a button that did not need to be there, or none on a message SleePO missed.
// Returns null for English (or too little to tell); { name: null } when it is not English but which language is unclear.

const WORDS: Record<string, string> = {
  English: 'the and to of for that with this be you are it we will have our your from at can please thanks thank not or by would if but all has been they there what which when were should could about',
  French: 'le la les de des du et est pour que qui dans une nous vous sur pas avec cette ce au aux je il elle sont merci bonjour être mais ou par leur très bien cordialement nos votre vos été fait en un',
  German: 'der die das und ist nicht mit für von zu den dem ein eine ich wir sie auf auch es sich im bei wie oder danke bitte wird werden haben hat noch nach aus einen einem uns ihr ihnen grüße gruß viele freundlichen gerne',
  Spanish: 'el la los las de y que en es por para con una un se del al como gracias saludos su sus nos lo le está pero más muy este esta estamos usted',
  Italian: 'il di che la con sono una un del della gli le ho ha grazie saluti anche questo questa nel alla al ci si cordiali buongiorno',
  Portuguese: 'o de que do da em um uma para com não os no na por mais obrigado obrigada cumprimentos seu sua você nós está',
  Dutch: 'de het een en van ik je dat niet op met voor zijn er maar ook wij jullie bedankt groeten aan te dank graag',
}
const SETS = Object.fromEntries(Object.entries(WORDS).map(([k, v]) => [k, new Set(v.split(' '))])) as Record<string, Set<string>>
const FOREIGN = new Set(Object.entries(WORDS).filter(([k]) => k !== 'English').flatMap(([, v]) => v.split(' ')).filter((w) => !SETS.English.has(w)))
const ELISION = /^(?:l|d|qu|n|j|c|s|m|t)['’]\p{L}/u   // l'équipe, qu'il, n'est: French (Italian shares a few)

const count = (s: string, re: RegExp) => s.match(re)?.length ?? 0

export function notEnglish(text: string): { name: string | null } | null {
  const t = (text || '').slice(0, 6000).replace(/https?:\/\/\S+|www\.\S+|[\w.+-]+@[\w-]+(?:\.[\w-]+)+/g, ' ')
  const letters = count(t, /\p{L}/gu)
  if (letters < 8) return null
  const other = letters - count(t, /\p{Script=Latin}/gu)
  if (other >= 12 && other / letters >= 0.2) {   // another script
    const kana = count(t, /[\p{Script=Hiragana}\p{Script=Katakana}]/gu), hangul = count(t, /\p{Script=Hangul}/gu), han = count(t, /\p{Script=Han}/gu)
    const cyr = count(t, /\p{Script=Cyrillic}/gu)
    const by: [number, string][] = [[kana >= 2 ? kana + han : 0, 'Japanese'], [hangul, 'Korean'], [kana < 2 ? han : 0, 'Chinese'],
      [cyr, /[іїєґ]/iu.test(t) ? 'Ukrainian' : 'Russian'], [count(t, /\p{Script=Greek}/gu), 'Greek'], [count(t, /\p{Script=Arabic}/gu), 'Arabic'],
      [count(t, /\p{Script=Hebrew}/gu), 'Hebrew'], [count(t, /\p{Script=Thai}/gu), 'Thai']]
    const [n, name] = by.reduce((a, b) => (b[0] > a[0] ? b : a))
    return { name: n > 0 ? name : null }
  }
  const words = (t.toLowerCase().match(/\p{L}+(?:['’-]\p{L}+)*/gu) ?? []).filter((w) => w.length > 1)
  if (words.length < 3) return null
  const en = words.filter((w) => SETS.English.has(w)).length
  const fr = words.filter((w) => ELISION.test(w)).length
  const foreign = words.filter((w) => FOREIGN.has(w)).length + fr
  if (!(foreign >= 3 && foreign > en * 1.2) && !(foreign >= 2 && en === 0)) return null
  const scores = Object.keys(SETS).filter((k) => k !== 'English')
    .map((k) => [k, words.filter((w) => SETS[k].has(w)).length + (k === 'French' ? fr : 0)] as const).sort((a, b) => b[1] - a[1])
  const [[best, a], [, b]] = scores
  return { name: a >= 2 && a >= b * 1.5 ? best : null }
}
