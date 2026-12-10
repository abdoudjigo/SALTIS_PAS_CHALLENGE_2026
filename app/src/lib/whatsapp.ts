import { config } from '../config'

/** Lien qui ouvre la conversation avec le bot WhatsApp (téléphone : l'application ; ordinateur : WhatsApp Web).
 *  Chaîne vide quand aucun numéro n'est configuré : le lien n'est alors pas affiché. */
export function lienWhatsapp(numero = config.whatsappNumero, message = config.whatsappMessage): string {
  if (!numero) return ''
  return `https://wa.me/${numero}?text=${encodeURIComponent(message)}`
}
