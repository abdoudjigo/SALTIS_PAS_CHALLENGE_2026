import clsx from 'clsx'
import { ArrowDown, ArrowRight, ArrowUpRight, CalendarDays, CloudRain, CloudSun, Layers, MessageCircle, ShieldAlert, Sprout, Truck, Wheat, X, type LucideIcon } from 'lucide-react'
import { lazy, Suspense, useEffect, useMemo, useRef, useState, type CSSProperties, type ReactNode } from 'react'
import { useLocation } from 'react-router'
import { useCarte, useReferentiels, useTerritoires, useVulnerabilite } from '../hooks/donnees'
import { Entete, type Chapitre } from '../landing/Entete'
import { PiedDePage } from '../landing/PiedDePage'
import { Portes } from '../landing/Portes'
import { Sources } from '../landing/Sources'
import { libelle, mm, nombre } from '../lib/format'
import { ACCUEIL, useMeta } from '../lib/meta'
import type { VueCarte } from '../scene/carte/Carte'
import { couleurAnomalie, couleurVulnerabilite, NIVEAUX, NON_DISPONIBLE } from '../scene/carte/couleurs'
import { useContours, useContoursZones } from '../scene/carte/fonds'
import { cleZone, SENEGAL, ZONES } from '../scene/carte/geo'
import type { NiveauAdequation } from '../types/marts'
import { useModeRendu } from '../lib/modeRendu'
import { lienWhatsapp } from '../lib/whatsapp'

const Carte = lazy(() => import('../scene/carte/Carte'))

type Etape = 'zones' | 'ciel' | 'terre' | 'decision' | 'entrer'

const CHAPITRES: Chapitre[] = [
  { id: 'zones', libelle: 'Les 6 zones' },
  { id: 'ciel', libelle: 'Le ciel' },
  { id: 'terre', libelle: 'La terre' },
  { id: 'decision', libelle: 'La décision' },
  { id: 'entrer', libelle: 'Deux portes' },
]

const delai = (s: number) => ({ '--delai': `${s}s` }) as CSSProperties
const ORDRE_NIVEAUX: NiveauAdequation[] = ['adaptée', 'à risque', 'déconseillée', 'irrigation requise']

function useLargeEcran() {
  const [large, setLarge] = useState(() => window.matchMedia('(min-width: 1024px)').matches)
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 1024px)')
    const suivre = () => setLarge(mq.matches)
    mq.addEventListener('change', suivre)
    return () => mq.removeEventListener('change', suivre)
  }, [])
  return large
}

/** Révèle les éléments `.reveler` quand ils entrent à l'écran et suit le chapitre en cours. */
function useRecit(surChapitre: (id: Etape) => void) {
  const rappel = useRef(surChapitre)
  useEffect(() => {
    rappel.current = surChapitre
  })
  useEffect(() => {
    const reveler = new IntersectionObserver(
      (entrees) => entrees.forEach((e) => e.isIntersecting && e.target.classList.add('vu')),
      { threshold: 0.2 },
    )
    document.querySelectorAll('.reveler').forEach((el) => reveler.observe(el))
    const chapitres = new IntersectionObserver(
      (entrees) => entrees.forEach((e) => e.isIntersecting && rappel.current(e.target.id as Etape)),
      { rootMargin: '-45% 0px -45% 0px' },
    )
    document.querySelectorAll('[data-chapitre]').forEach((el) => chapitres.observe(el))
    return () => {
      reveler.disconnect()
      chapitres.disconnect()
    }
  }, [])
}

function Legende({ titre, gauche, droite, degrade }: { titre: string; gauche: string; droite: string; degrade: string }) {
  return (
    <div className="mt-5">
      <p className="text-2xs font-medium tracking-etiquette text-encre-douce uppercase">{titre}</p>
      <div className="mt-2 h-2 rounded-full" style={{ background: degrade }} />
      <div className="mt-1.5 flex justify-between text-xs text-encre-douce"><span>{gauche}</span><span>{droite}</span></div>
    </div>
  )
}

function Points({ points, teinte }: { points: [LucideIcon, string][]; teinte: string }) {
  return (
    <ul className="mt-4 space-y-2.5 border-t border-trait pt-4 sm:mt-5 sm:space-y-3 sm:pt-5">
      {points.map(([Icone, texte]) => (
        <li key={texte} className="flex items-start gap-3 text-sm leading-snug text-encre sm:text-md">
          <span className={clsx('point-3d grid size-8 shrink-0 place-items-center rounded-xl bg-white sm:size-9', teinte)}><Icone className="size-[18px]" aria-hidden /></span>
          <span className="pt-1 sm:pt-1.5">{texte}</span>
        </li>
      ))}
    </ul>
  )
}

function Recit({ id, cote, surtitre, titre, children }: { id: Etape; cote: 'gauche' | 'droite'; surtitre: string; titre: string; children: ReactNode }) {
  return (
    <section id={id} data-chapitre className="pointer-events-none relative flex min-h-svh snap-start snap-always scroll-mt-0 items-end px-4 pb-[12svh] sm:px-8 lg:items-center lg:px-[6vw] lg:pb-0">
      <div className={clsx('fiche reveler pointer-events-auto w-full max-w-[27rem] rounded-3xl p-5 sm:p-8', cote === 'droite' && 'lg:ml-auto')}>
        <p className="text-2xs font-medium tracking-etiquette text-encre-douce uppercase">{surtitre}</p>
        <h2 className="mt-2 font-titre text-[1.65rem] leading-tight font-semibold text-encre sm:text-titre-recit">{titre}</h2>
        {children}
      </div>
    </section>
  )
}

function Chiffre({ valeur, texte, teinte }: { valeur: string; texte: string; teinte?: string }) {
  return (
    <div>
      <p className={clsx('font-titre text-4xl leading-none font-semibold tabular-nums', teinte ?? 'text-encre')}>{valeur}</p>
      <p className="mt-1.5 text-sm leading-snug text-encre-douce">{texte}</p>
    </div>
  )
}

export default function Landing() {
  useMeta(ACCUEIL)
  const { hash } = useLocation()
  const mode = useModeRendu()
  const large = useLargeEcran()
  const { data: ref } = useReferentiels()
  const campagne = ref?.campagnes.at(-1)
  const { data: saison } = useCarte(campagne)
  const { data: vulnerabilite } = useVulnerabilite()
  const { data: territoires } = useTerritoires()
  // Contours (~80 Ko compressés) : seulement pour le globe ; sans lui (connexion lente…), rien à télécharger
  const { data: contours } = useContours(mode.globe)
  const { data: contoursZones } = useContoursZones(mode.globe)

  const [etape, setEtape] = useState<Etape>('zones')
  const [arrive, setArrive] = useState(false)
  // Zone montrée (survol de la carte ou de la légende, toucher sur mobile) : allumée, nommée et décrite dans la fiche
  const [zone, setZone] = useState<string | null>(null)
  const fermeture = useRef(0)
  const montrerZone = (cle: string) => {
    clearTimeout(fermeture.current)
    setZone(cle)
  }
  // Petit délai : passer d'une zone à l'autre ne fait pas clignoter la fiche
  const cacherZone = () => {
    // Écran tactile : la fiche reste ouverte jusqu'à la croix, un toucher ailleurs ou une autre zone (sinon le
    // simple fait de toucher la fiche, qui fait perdre le focus à la pastille, la refermait sous le doigt)
    if (!window.matchMedia('(hover: hover)').matches) return
    clearTimeout(fermeture.current)
    fermeture.current = window.setTimeout(() => setZone(null), 130)
  }
  const [cultureChoisie, setCulture] = useState<string | null>(null)
  const [portes, setPortes] = useState(false)
  useRecit(setEtape)
  // Hors du hero, aucune zone montrée
  const zoneMontree = etape === 'zones' ? zone : null

  // Le globe tourne un instant, puis la caméra descend sur le Sénégal et les 6 zones s'allument
  useEffect(() => {
    const t = setTimeout(() => setArrive(true), mode.animations ? 2600 : 0)
    return () => clearTimeout(t)
  }, [mode.animations])
  useEffect(() => {
    if (hash) document.querySelector(hash)?.scrollIntoView()
  }, [hash])
  // Au doigt (pas de survol) : toucher ailleurs que sur une zone efface la fiche ; Échap aussi
  useEffect(() => {
    if (!zone) return
    const toucher = (e: PointerEvent) => {
      if (e.pointerType === 'mouse') return
      const cible = e.target as Element
      if (!cible.closest('[data-zone], .mapboxgl-canvas')) setZone(null)
    }
    const echap = (e: KeyboardEvent) => e.key === 'Escape' && setZone(null)
    document.addEventListener('pointerdown', toucher)
    window.addEventListener('keydown', echap)
    return () => {
      document.removeEventListener('pointerdown', toucher)
      window.removeEventListener('keydown', echap)
    }
  }, [zone])
  useEffect(() => () => clearTimeout(fermeture.current), [])
  useEffect(() => {
    if (!portes) return
    const fermer = (e: KeyboardEvent) => e.key === 'Escape' && setPortes(false)
    window.addEventListener('keydown', fermer)
    return () => window.removeEventListener('keydown', fermer)
  }, [portes])

  // --- Chiffres tirés de l'API ---------------------------------------------------------------
  const cultures = useMemo(() => {
    const compte = new Map<string, number>()
    territoires?.forEach((t) => t.meilleur_niveau_adequation && compte.set(t.culture, (compte.get(t.culture) ?? 0) + 1))
    return [...compte].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([c]) => c)
  }, [territoires])
  const culture = cultureChoisie ?? cultures[0] ?? null

  const niveaux = useMemo(() => {
    const lignes = territoires?.filter((t) => t.culture === culture) ?? []
    return ORDRE_NIVEAUX.map((n) => ({ niveau: n, nb: lignes.filter((t) => t.meilleur_niveau_adequation === n).length })).filter((n) => n.nb > 0)
  }, [territoires, culture])

  const ficheZone = useMemo(() => {
    const z = ZONES.find((x) => x.cle === zoneMontree)
    if (!z) return null
    const deps = saison?.filter((l) => cleZone(l.zone_agroecologique) === z.cle) ?? []
    const normales = deps.map((l) => l.pluie_saison_normale_mm).filter((v): v is number => v !== null)
    const adaptees = new Map<string, number>()
    territoires?.forEach((t) => cleZone(t.zone_agroecologique) === z.cle && t.meilleur_niveau_adequation === 'adaptée' && adaptees.set(t.culture, (adaptees.get(t.culture) ?? 0) + 1))
    return {
      ...z,
      nbDepartements: deps.length,
      pluie: normales.length ? [Math.min(...normales), Math.max(...normales)] : null,
      cultures: [...adaptees].sort((a, b) => b[1] - a[1]).slice(0, 3).map(([c]) => c),
    }
  }, [zoneMontree, saison, territoires])

  // --- La carte suit le récit ------------------------------------------------------------------
  // Couleurs par département : calculées une fois par jeu de données, pas à chaque survol ni à chaque chapitre
  const teintesCiel = useMemo(() => new Map(saison?.map((l) => [l.code_departement, { couleur: couleurAnomalie(l.anomalie_pluie_saison_pct) }])), [saison])
  const teintesTerre = useMemo(
    () => new Map(vulnerabilite?.map((v) => [v.code_departement, { couleur: couleurVulnerabilite(v.score_vulnerabilite), hauteur: (v.score_vulnerabilite ?? 0) * 650 }])),
    [vulnerabilite],
  )
  const teintesDecision = useMemo(
    () => new Map(territoires?.filter((t) => t.culture === culture).map((t) => [t.code_departement, { couleur: t.meilleur_niveau_adequation ? NIVEAUX[t.meilleur_niveau_adequation].couleur : NON_DISPONIBLE }])),
    [territoires, culture],
  )
  const vue = useMemo<VueCarte>(() => {
    const marge = (cote: 'gauche' | 'droite') =>
      large
        ? { top: 90, bottom: 40, left: cote === 'gauche' ? window.innerWidth * 0.42 : 40, right: cote === 'droite' ? window.innerWidth * 0.4 : 40 }
        : { top: 76, left: 12, right: 12, bottom: window.innerHeight * 0.5 }
    const pays = (cote: 'gauche' | 'droite', inclinaison = 0, cap = 0) => ({ emprise: SENEGAL.emprise, marge: marge(cote), inclinaison, cap, duree: 2400 })

    if (etape === 'zones') {
      // Seul le globe est de nuit ; dès la descente sur le Sénégal, la carte repasse en jour clair
      if (!arrive) return { ambiance: 'clair', camera: { centre: [-36, 17], zoom: large ? 1.75 : 0.9, marge: marge('gauche') }, derive: mode.animations, vent: mode.animations }
      return { ambiance: 'clair', camera: { ...pays('gauche'), duree: 5200 }, zones: { accent: zoneMontree } }
    }
    if (etape === 'ciel') return { ambiance: 'clair', camera: pays('droite'), pluie: mode.animations ? 0.45 : 0, departements: teintesCiel }
    if (etape === 'terre') return { ambiance: 'clair', camera: pays('gauche', 52, -14), relief: true, departements: teintesTerre }
    return { ambiance: 'clair', camera: pays('droite'), departements: teintesDecision }
  }, [etape, arrive, zoneMontree, large, mode.animations, teintesCiel, teintesTerre, teintesDecision])

  return (
    <div className="landing relative bg-white text-encre">
      <Entete chapitres={CHAPITRES} actif={etape} onEntrer={() => setPortes(true)} />

      {/* La carte reste en place ; la page défile par-dessus */}
      <div className="fixed inset-0" aria-hidden>
        {mode.globe ? (
          <Suspense fallback={null}>
            <Carte vue={vue} contours={contours} contoursZones={contoursZones} departements={ref?.departements} interactive={false} vitrine
              onZone={montrerZone} onSurvolZone={(cle) => (cle ? montrerZone(cle) : cacherZone())} onHorsZone={() => setZone(null)} />
          </Suspense>
        ) : (
          <div className="size-full bg-[radial-gradient(60%_50%_at_70%_40%,#dcecf8,transparent),radial-gradient(40%_40%_at_30%_80%,#eef6f0,transparent)]" />
        )}
      </div>

      {/* La page laisse passer la souris jusqu'à la carte ; seuls les blocs de contenu la captent */}
      <main className="pointer-events-none relative">
        {/* --- Hero : du globe aux 6 zones agroécologiques ------------------------------------ */}
        <section id="zones" data-chapitre className="pointer-events-none relative flex min-h-svh snap-start snap-always flex-col justify-end px-4 pt-[44svh] pb-6 sm:px-8 sm:pt-28 lg:justify-start lg:px-[6vw] lg:pt-32 lg:pb-[clamp(10rem,24svh,14rem)]">
          <div className="voile-clair absolute inset-0" aria-hidden />
          <div className="aurore absolute inset-0" aria-hidden />
          {/* Téléphone : la carte occupe le haut de l'écran, le texte se lit en dessous sur un fond clair (jamais sur les couleurs) */}
          <div className="absolute inset-x-0 top-[36svh] bottom-0 bg-linear-to-b from-white/0 via-white/95 via-30% to-white sm:hidden" aria-hidden />
          {/* Ordinateur : le bloc occupe toute la hauteur de la colonne gauche, en trois temps (marque, accueil, action) */}
          <div className="pointer-events-auto relative max-w-[35rem] lg:flex lg:max-w-[min(40rem,44vw)] lg:flex-1 lg:flex-col lg:justify-between lg:gap-12">
            <div className="vitrine-entree">
              <p className="flex items-center gap-3 text-xs font-semibold tracking-[0.18em] text-encre-douce uppercase">
                <span className="h-px w-8 bg-encre-douce/50" aria-hidden />Aide à la décision agricole
              </p>
              <p className="mt-3 font-titre text-xl leading-snug font-medium text-pretty text-encre sm:mt-4 sm:text-[1.75rem] lg:text-[2rem]">
                <span className="font-semibold text-pluie-500">Assaman</span>-<span className="font-semibold text-terre-500">Suuf</span>, votre plateforme web d’intelligence artificielle pour vos décisions agricoles.
              </p>
            </div>

            <div className="mt-6 sm:mt-10 lg:mt-0">
              <h1 className="vitrine-entree font-titre text-titre-hero font-semibold text-balance text-encre" style={delai(0.1)} lang="wo">
                Dalal ak <span className="text-pluie-500">jàmm</span>.
              </h1>
              <p className="vitrine-entree mt-2 font-titre text-xl text-encre-douce italic sm:mt-3 sm:text-2xl" style={delai(0.18)}>Bienvenue.</p>
            </div>

            <div className="mt-5 sm:mt-8 lg:mt-0 lg:border-t lg:border-trait lg:pt-8">
              <p className="vitrine-entree max-w-xl text-base leading-relaxed text-pretty text-encre-douce max-sm:hidden sm:text-lg sm:text-justify sm:hyphens-auto" style={delai(0.25)} lang="fr">
                La pluie, le sol et les cultures des 45 départements du Sénégal, réunis sur une seule carte pour savoir quoi semer et où porter les intrants.
              </p>
              <div className="vitrine-entree mt-1 flex flex-wrap items-center gap-3 sm:mt-7" style={delai(0.4)}>
                {/* L'appel à l'action « Entrer », puis WhatsApp pour l'agriculteur (sans application) ; le récit reste un simple lien */}
                <button type="button" onClick={() => setPortes(true)} className="bouton-action group min-h-12 pr-5 pl-6 text-md">
                  Entrer dans la carte <ArrowRight className="size-4 transition-transform duration-300 group-hover:translate-x-0.5" aria-hidden />
                </button>
                {lienWhatsapp() && (
                  <a href={lienWhatsapp()} target="_blank" rel="noopener noreferrer"
                    className="inline-flex min-h-12 shrink-0 items-center gap-2 rounded-full border border-[#25D366]/60 bg-white pr-5 pl-4 text-md font-semibold whitespace-nowrap text-[#128C7E] shadow-[0_10px_24px_-16px_rgb(18_57_31/0.5)] transition hover:bg-[#25D366]/10 active:scale-[0.98]">
                    <MessageCircle className="size-5" aria-hidden />Sur WhatsApp
                    <span className="sr-only">: posez vos questions par écrit ou en vocal (nouvel onglet)</span>
                  </a>
                )}
                <a href="#ciel" className="inline-flex min-h-12 items-center gap-2 px-2 text-md font-medium text-encre-douce underline-offset-4 transition hover:text-encre hover:underline">
                  Voir le récit <ArrowDown className="size-4" aria-hidden />
                </a>
              </div>
            </div>
          </div>

          {/* Les 6 zones : le survol (ou le toucher) allume la zone sur la carte et montre sa fiche */}
          <div className="pointer-events-auto relative mt-9 lg:absolute lg:inset-x-[6vw] lg:bottom-7 lg:mt-0">
            {ficheZone && (
              <div key={ficheZone.cle} aria-live="polite" data-zone=""
                className="fiche fiche-zone pointer-events-auto fixed max-lg:bg-white! inset-x-0 bottom-0 z-50 max-h-[75svh] overflow-y-auto overscroll-contain rounded-t-[1.75rem] px-5 pt-2 pb-[max(1.25rem,env(safe-area-inset-bottom))] lg:pointer-events-none lg:absolute lg:inset-x-auto lg:right-0 lg:bottom-full lg:z-10 lg:mb-4 lg:max-h-none lg:w-[24rem] lg:overflow-visible lg:rounded-3xl lg:p-5">
                {/* Téléphone : une feuille qui monte du bas, comme dans une application (poignée, croix, action) */}
                <span className="mx-auto mb-3 block h-1.5 w-10 rounded-full bg-trait lg:hidden" aria-hidden />
                <div className="flex items-start justify-between gap-4">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 font-titre text-xl font-semibold tracking-tight">
                      <span className="size-2.5 rounded-full" style={{ background: ficheZone.couleur }} aria-hidden />
                      {ficheZone.nom}
                    </p>
                    <p className="mt-1 text-sm leading-relaxed text-encre-douce">{ficheZone.repere}</p>
                  </div>
                  <button type="button" onClick={() => setZone(null)} aria-label="Fermer la fiche"
                    className="-mt-1 -mr-2 grid size-11 shrink-0 place-items-center rounded-full text-encre-douce active:bg-vert-50 lg:hidden"><X className="size-5" aria-hidden /></button>
                </div>
                <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 border-t border-trait pt-4 text-sm">
                  <div>
                    <dt className="text-xs text-encre-douce">Départements</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums">{ficheZone.nbDepartements || '—'}</dd>
                  </div>
                  <div>
                    <dt className="text-xs text-encre-douce">Pluie normale de la saison</dt>
                    <dd className="mt-0.5 font-semibold tabular-nums">{ficheZone.pluie ? `${nombre(ficheZone.pluie[0])} à ${mm(ficheZone.pluie[1])}` : 'non disponible'}</dd>
                  </div>
                  {ficheZone.cultures.length > 0 && (
                    <div className="col-span-2">
                      <dt className="text-xs text-encre-douce">Cultures le plus souvent adaptées</dt>
                      <dd className="mt-1.5 flex flex-wrap gap-1.5">
                        {ficheZone.cultures.map((c) => <span key={c} className="rounded-full bg-vert-50 px-2.5 py-1 text-xs font-medium text-vert-700">{libelle(c)}</span>)}
                      </dd>
                    </div>
                  )}
                </dl>
                <button type="button" onClick={() => setPortes(true)} className="bouton-action mt-5 min-h-12 w-full text-md lg:hidden">
                  Explorer sur la carte <ArrowRight className="size-4" aria-hidden />
                </button>
              </div>
            )}
            <p className="mb-2.5 text-2xs font-medium tracking-etiquette text-encre-douce uppercase">6 zones agroécologiques</p>
            <div className="-mx-4 flex snap-x snap-mandatory scroll-px-4 gap-2 overflow-x-auto overscroll-x-contain px-4 pb-1 [scrollbar-width:none] sm:mx-0 sm:flex-wrap sm:px-0">
              {ZONES.map((z, i) => (
                <button
                  key={z.cle}
                  type="button"
                  data-zone={z.cle}
                  onClick={() => montrerZone(z.cle)}
                  onMouseEnter={() => montrerZone(z.cle)}
                  onMouseLeave={cacherZone}
                  onFocus={() => montrerZone(z.cle)}
                  onBlur={cacherZone}
                  aria-current={zoneMontree === z.cle ? 'true' : undefined}
                  style={delai(0.5 + i * 0.07)}
                  className={clsx(
                    'vitrine-entree inline-flex min-h-11 shrink-0 snap-start items-center gap-2 rounded-full border px-3.5 text-sm font-medium whitespace-nowrap transition duration-300',
                    zoneMontree === z.cle ? 'border-encre bg-encre text-white' : 'border-trait bg-white/80 text-encre backdrop-blur hover:border-encre/40',
                  )}
                >
                  <span className="size-2 rounded-full" style={{ background: z.couleur }} aria-hidden />
                  {z.nom}
                </button>
              ))}
            </div>
          </div>
        </section>

        {/* --- Le récit : la carte change à chaque chapitre ------------------------------------ */}
        <Recit id="ciel" cote="droite" surtitre="Assaman · le ciel" titre="La pluie, suivie et annoncée">
          <p className="mt-3 text-md leading-relaxed text-encre-douce max-sm:hidden">
            La pluie de chaque département : ce qui est tombé, la normale, et la prévision pour la saison.
          </p>
          <Points teinte="text-pluie-700" points={[
            [CloudRain, 'La pluie de la saison, décade par décade, comparée à la normale'],
            [CalendarDays, 'Le début et la fin de la saison des pluies, et les séquences sèches'],
            [CloudSun, 'Une prévision de la saison avant les semis'],
          ]} />
          <Legende titre={campagne ? `Sur la carte : la pluie ${campagne} face à la normale` : 'Sur la carte : la pluie face à la normale'} gauche="Plus sec" droite="Plus arrosé" degrade="linear-gradient(to right,#8a5527,#d9a56b,#f1ece0,#8fc0e6,#1b5a8e)" />
        </Recit>

        <Recit id="terre" cote="gauche" surtitre="Suuf · la terre" titre="Le sol et les territoires fragiles">
          <p className="mt-3 text-md leading-relaxed text-encre-douce max-sm:hidden">
            La terre de chaque département : son sol, ses rendements passés, et sa fragilité quand la saison est mauvaise.
          </p>
          <Points teinte="text-terre-700" points={[
            [Layers, 'Le sol : texture, acidité, eau qu’il retient'],
            [Wheat, `Les rendements de ${ref ? ref.cultures.length : 11} cultures depuis 1981`],
            [ShieldAlert, 'Les départements les plus fragiles, pour aider en priorité'],
          ]} />
          <Legende titre="Sur la carte : la fragilité (hauteur des volumes)" gauche="Moins fragile" droite="Plus fragile" degrade="linear-gradient(to right,#fdf0d2,#f2b544,#e07a3a,#a3311c)" />
        </Recit>

        <Recit id="decision" cote="droite" surtitre="La décision" titre="Semer au bon endroit, au bon moment">
          <p className="mt-3 text-md leading-relaxed text-encre-douce max-sm:hidden">
            Le ciel et la terre réunis : quoi semer, quand semer, et où porter les intrants.
          </p>
          <Points teinte="text-vert-700" points={[
            [Sprout, 'La culture et la variété adaptées à chaque département'],
            [CalendarDays, 'La bonne date de semis'],
            [Truck, 'Les besoins en semences et engrais, et leur répartition'],
          ]} />
          <p className="mt-5 text-sm font-medium text-encre">Choisissez une culture pour l'afficher sur la carte.</p>
          <div className="mt-3 flex flex-wrap gap-2">
            {cultures.map((c) => (
              <button key={c} type="button" onClick={() => setCulture(c)} aria-pressed={c === culture}
                className={clsx('min-h-10 rounded-full border px-3.5 text-sm font-medium transition duration-300', c === culture ? 'border-vert-700 bg-vert-700 text-white' : 'border-trait text-encre hover:border-encre/40')}>
                {libelle(c)}
              </button>
            ))}
          </div>
          <ul className="mt-6 space-y-2.5 border-t border-trait pt-5 text-sm">
            {niveaux.map((n) => (
              <li key={n.niveau} className="flex items-center gap-3">
                <span className="size-2.5 rounded-full" style={{ background: NIVEAUX[n.niveau].couleur }} aria-hidden />
                <span className="flex-1">{NIVEAUX[n.niveau].libelle}</span>
                <span className="font-semibold tabular-nums">{n.nb} <span className="font-normal text-encre-douce">dép.</span></span>
              </li>
            ))}
          </ul>
          <p className="mt-5 text-xs leading-relaxed text-encre-douce">Meilleur niveau parmi les cycles court, moyen et long, dans les départements où la culture a une superficie de référence.</p>
        </Recit>

        {/* --- Les deux portes ---------------------------------------------------------------- */}
        <section id="entrer" data-chapitre className="fond-ciel pointer-events-auto relative snap-start px-4 pt-24 pb-36 sm:px-8 lg:px-[6vw] lg:pt-36 lg:pb-48">
          <div className="mx-auto max-w-5xl">
            <p className="reveler text-2xs font-medium tracking-etiquette text-encre-douce uppercase">Deux portes d'entrée</p>
            <h2 className="reveler mt-3 max-w-2xl font-titre text-titre-section font-semibold text-balance" style={delai(0.05)}>
              La même carte, lue à votre échelle.
            </h2>
            <div className="reveler mt-12" style={delai(0.12)}><Portes /></div>
            {lienWhatsapp() && (
              <a href={lienWhatsapp()} target="_blank" rel="noopener noreferrer"
                className="reveler group mt-5 flex flex-col gap-4 rounded-3xl border border-[#25D366]/35 bg-white p-6 sm:flex-row sm:items-center sm:p-8" style={delai(0.16)}>
                <span className="grid size-12 shrink-0 place-items-center rounded-2xl bg-[#25D366]/15 text-[#128C7E]">
                  <MessageCircle className="size-6" aria-hidden />
                </span>
                <span className="flex-1">
                  <span className="block font-titre text-2xl font-semibold text-encre">Agriculteur, sur WhatsApp</span>
                  <span className="mt-1 block leading-relaxed text-encre-douce">
                    Posez votre question par écrit ou en note vocale, en wolof ou en français. La réponse arrive en texte et en vocal, sans application à installer.
                  </span>
                </span>
                <span className="inline-flex items-center gap-2 text-sm font-semibold text-[#128C7E]">
                  Ouvrir WhatsApp<ArrowUpRight className="size-4 transition group-hover:-translate-y-0.5 group-hover:translate-x-0.5" aria-hidden />
                  <span className="sr-only">(nouvel onglet)</span>
                </span>
              </a>
            )}

            <Sources className="reveler mt-24" />

            <div className="reveler mt-24 grid gap-10 border-t border-trait pt-12 lg:grid-cols-[1.1fr_1fr] lg:gap-20">
              <div>
                <h3 className="font-titre text-3xl leading-tight font-semibold tracking-tight">Ce que nous ne savons pas, nous l'écrivons.</h3>
                <p className="mt-4 max-w-lg leading-relaxed text-encre-douce">
                  Une valeur absente s'affiche « non disponible », jamais zéro. Une dose qui n'a pas été validée porte la mention « à confirmer ».
                  La vulnérabilité d'un département est relative et indicative, et c'est écrit à côté du chiffre.
                </p>
              </div>
              <div className="grid grid-cols-2 gap-x-8 gap-y-7">
                <Chiffre valeur="45" texte="départements suivis, saison après saison depuis 1981" />
                <Chiffre valeur="3" texte="modèles de prévision : la pluie de la saison, le semis, la récolte" />
                <Chiffre valeur={ref ? String(ref.cultures.length) : '11'} texte="cultures, avec leurs cycles court, moyen et long" />
                <Chiffre valeur="6" texte="zones agroécologiques, du fleuve à la Casamance" />
              </div>
            </div>
          </div>
        </section>

        <PiedDePage />
      </main>

      {/* --- Pop-up d'entrée ------------------------------------------------------------------ */}
      {portes && (
        <div className="fixed inset-0 z-50 grid place-items-center overflow-y-auto bg-white/80 p-4 backdrop-blur-md" role="dialog" aria-modal="true" aria-label="Choisir son profil" onClick={() => setPortes(false)}>
          <div className="w-full max-w-3xl" onClick={(e) => e.stopPropagation()}>
            <div className="mb-5 flex items-end justify-between gap-4">
              <h2 className="surgir font-titre text-3xl font-semibold tracking-tight sm:text-4xl">Choisissez votre profil</h2>
              <button type="button" onClick={() => setPortes(false)} aria-label="Fermer" className="grid size-11 place-items-center rounded-full border border-trait bg-white text-encre transition hover:border-encre/40">
                <X className="size-5" />
              </button>
            </div>
            <Portes compact />
          </div>
        </div>
      )}
    </div>
  )
}
