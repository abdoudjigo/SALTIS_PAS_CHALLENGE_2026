import { describe, expect, it } from 'vitest'
import { lienWhatsapp } from './whatsapp'

describe('lienWhatsapp', () => {
  it('rien sans numéro', () => expect(lienWhatsapp('', 'start')).toBe(''))
  it('message prérempli encodé', () =>
    expect(lienWhatsapp('14155238886', 'join vert-champ')).toBe('https://wa.me/14155238886?text=join%20vert-champ'))
})
