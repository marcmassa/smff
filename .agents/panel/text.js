// Every word of the page, in both languages. `{n}` is a value and **bold** is ours: no text of a project goes through here
// as markup. Of `[one|more]`, the first is said of one thing. Other files like this one go in `learn`.
import { TEXT as ACT } from './text-act.js';
import { TEXT as ADD } from './text-add.js';
import { TEXT as DECIDE } from './text-decide.js';
import { TEXT as MODULES } from './text-modules.js';
import { TEXT as NOW } from './text-now.js';
import { TEXT as READ } from './text-read.js';
import { TEXT as REASONS } from './text-reasons.js';

export const TEXT = {
  'live.on': ['En vivo', 'Live'],
  'live.reading': ['Leyendo', 'Reading'],
  'live.stopped': ['Sin conexión', 'Not connected'],
  'live.refused': ['Sin permiso', 'Not allowed'],
  'views': ['Vistas', 'Views'],
  'view.projects': ['Proyectos', 'Projects'],
  'theme.dark': ['Cambiar a oscuro', 'Switch to dark'],
  'theme.light': ['Cambiar a claro', 'Switch to light'],
  'reading.title': ['Leyendo tus proyectos', 'Reading your projects'],
  'reading.why': ['La primera vez tarda un poco más: se lee la historia de cada uno.', 'The first time takes a little longer: the history of each one is read.'],
  'address.title': ['A esta dirección le falta la clave', 'This address is missing its key'],
  'address.why': ['El panel solo enseña tus proyectos a quien trae su clave. Abre entera la dirección que escribió en la terminal, con lo que va detrás de #.', 'The panel only shows your projects to whoever has its key. Open the whole address it printed in the terminal, with what comes after #.'],
  'refused.title': ['Esta clave ya no sirve', 'This key no longer works'],
  'refused.why': ['El panel crea una clave nueva cada vez que arranca. Abre la última dirección que escribió en la terminal.', 'The panel makes a new key each time it starts. Open the last address it printed in the terminal.'],
  'stopped.title': ['El panel no responde', 'The panel does not answer'],
  'stopped.why': ['Puede que se haya parado. Abre la dirección que escriba cuando lo arranques otra vez con', 'It may have stopped. Open the address it prints when you start it again with'],
  'stopped.old': ['Lo que ves es de las {time}.', 'What you see is from {time}.'],

  'say.projects': ['**{n} proyecto[|s]** en esta máquina', '**{n} project[|s]** on this machine'],
  'say.active': [', con **{n}** funcionalidad[|es] en marcha', ', with **{n}** feature[|s] in progress'],
  'say.blocked': [', **{n}** de ellas parada[|s]', ', **{n}** of them blocked'],
  'say.ready': [' y **{n}** aprobada[|s] sin empezar', ' and **{n}** approved and not begun'],
  'say.unread': [' **{n}** no se puede[|n] leer.', ' **{n}** cannot be read.'],
  'say.framework': [' El framework está al día en **{current}** y atrasado en **{behind}**.', ' The framework is up to date in **{current}** and behind in **{behind}**.'],
  'say.comparing': [' Comparando el framework de cada uno.', ' Comparing the framework of each one.'],
  'say.waiting': [' **{n} cosa[|s]** espera[|n] a una persona.', ' **{n} thing[|s]** wait[s|] for a person.'],
  'say.waiting.none': [' Nada espera a una persona.', ' Nothing waits for a person.'],

  'late': ['Tarda en leerse: lo que ves es de las {time}.', 'It takes long to read: what you see is from {time}.'],
  'late.first': ['Se está leyendo por primera vez.', 'It is being read for the first time.'],
  'waiting.title': ['Te espera a ti', 'Waiting for you'],
  'waiting.why': ['Lo que ningún agente puede decidir.', 'What no agent can decide.'],
  'waiting.none': ['Nada pendiente', 'Nothing pending'],
  'waiting.none.why': ['Aquí aparecerán las specs por aprobar, lo que se quede parado y las verificaciones que fallen.', 'Specs to approve, blocked features and verifications that fail will appear here.'],
  'waiting.approval': ['Aprobar la spec', 'Approve the spec'],
  'waiting.blocked': ['Desbloquear', 'Unblock'],
  'waiting.verification': ['Verificación fallida', 'Verification failed'],
  'waiting.since': ['desde {when}', '{when}'],
  'waiting.deduced': ['desde {when}, deducido', '{when}, deduced'],
  'waiting.undated': ['sin fecha', 'no date'],

  'projects.title': ['Tus proyectos', 'Your projects'],
  'column.verification': ['Verificación', 'Verification'],
  'column.framework': ['Framework', 'Framework'],
  'column.days': ['14 días', '14 days'],
  'stage.pending': ['Idea', 'Idea'],
  'stage.spec': ['Spec', 'Spec'],
  'stage.approval': ['Por aprobar', 'To approve'],
  'stage.ready': ['Lista', 'Ready'],
  'stage.building': ['En obra', 'Building'],
  'stage.review': ['En revisión', 'In review'],
  'stage.verification': ['Se verifica', 'Verifying'],
  'stage.main': ['En main', 'In main'],
  'stage.blocked': ['Parada', 'Blocked'],
  'stage.unknown': ['La etapa de {n} funcionalidad[|es] no se sabe: su lista dice {status}.', 'The stage of {n} feature[|s] is not known: its list says {status}.'],
  'features.none': ['Todavía no tiene funcionalidades', 'It has no features yet'],
  'commit.last': ['commit {when}', 'commit {when}'],
  'commit.none': ['sin commits', 'no commits'],
  'commit.unread': ['commits sin leer', 'commits not read'],
  'git.none': ['sin git', 'no git'],
  'uncommitted': ['{n} archivo[|s] sin commit', '{n} uncommitted file[|s]'],
  'uncommitted.none': ['nada sin commit', 'nothing uncommitted'],
  'uncommitted.unknown': ['cambios sin leer', 'changes not read'],
  'working': ['{n} agente[|s] trabajando', '{n} agent[|s] working'],

  'verification.pass': ['correcta', 'passed'],
  'verification.zones': ['correcta en lo que cambió', 'passed, for what changed'],
  'verification.fail': ['falló', 'failed'],
  'verification.interrupted': ['interrumpida', 'interrupted'],
  'verification.unknown': ['no se sabe si sigue', 'may still be running'],
  'verification.queued': ['{n} en cola', '{n} queued'],
  'verification.pass.old': ['correcta en un commit anterior', 'passed, for an earlier commit'],
  'verification.fail.old': ['falló en un commit anterior', 'failed, for an earlier commit'],
  'verification.before.pass': ['la anterior, correcta', 'the last one passed'],
  'verification.before.fail': ['la anterior falló', 'the last one failed'],

  'framework.comparing': ['comparando', 'comparing'],
  'framework.current': ['al día', 'up to date'],
  'framework.behind': ['atrasado', 'behind'],
  'framework.ahead': ['de otra versión', 'from another version'],
  'framework.origin': ['es el origen', 'is the origin'],
  'framework.no record': ['sin registro', 'no record'],
  'framework.not known': ['no se sabe', 'not known'],
  'framework.unrecorded.why': ['No guarda el registro de su instalación, así que no se puede comparar.', 'It has no record of its installation, so it cannot be compared.'],
  'framework.differ': ['{n} archivo[|s] distinto[|s]', '{n} file[|s] different'],
  'framework.files': ['por {n} archivo[|s]', 'by {n} file[|s]'],
  'framework.changed': ['{n} cambiado[|s] aquí', '{n} changed here'],
  'framework.unknown': ['{n} sin comparar', '{n} not compared'],

  'days.commits': ['{n} commit[|s]', '{n} commit[|s]'],
  'days.none': ['sin historia', 'no history'],
  'days.name': ['{n} commit[|s] en 14 días', '{n} commit[|s] in 14 days'],
  'days.day': ['{day}: {n} commit[|s]', '{day}: {n} commit[|s]'],

  'detail.folder': ['Carpeta', 'Folder'],
  'detail.commit': ['Último commit', 'Last commit'],
  'detail.commit.where': ['{id} en {branch}, {when}', '{id} on {branch}, {when}'],
  'detail.commit.apart': ['{id}, {when}', '{id}, {when}'],
  'detail.verification.took': [', tardó {time}', ', took {time}'],
  'detail.verification.open': ['empezó {when}', 'began {when}'],
  'detail.verification.none': ['Ninguna registrada en este proyecto.', 'None recorded in this project.'],
  'detail.uncommitted': ['Sin commit, por copia de trabajo', 'Uncommitted, by working copy'],
  'detail.gone': ['no está', 'not there'],
  'detail.unread': ['sin leer', 'not read'],
  'detail.framework.version': ['Instalado: {version}', 'Installed: {version}'],
  'detail.behind': ['{n} archivo[|s] atrasado[|s]', '{n} file[|s] behind'],
  'detail.changed': ['{n} archivo[|s] que este proyecto ha cambiado', '{n} file[|s] this project changed'],
  'detail.unknown': ['{n} archivo[|s] que no se puede[|n] comparar', '{n} file[|s] that cannot be compared'],
  'detail.days': ['Commits por día', 'Commits by day'],
  'detail.problems': ['Lo que no se ha podido leer', 'What could not be read'],
  'detail.skipped': ['{n} línea[|s] del registro no se entiende[|n] y se ha[|n] saltado.', '{n} line[|s] of the log [is|are] not understood and w[as|ere] skipped.'],

  'problem.absent': ['Su carpeta no está', 'Its folder is not there'],
  'problem.absent.why': ['Puede que se haya movido. Añade la carpeta nueva y quita esta de la lista.', 'It may have been moved. Add the new folder and take this one off the list.'],
  'problem.broken': ['No se puede leer este proyecto', 'This project cannot be read'],
  'problem.manifest': ['SMFF no está en esta carpeta o su configuración no se puede leer', 'SMFF is not in this folder, or its settings cannot be read'],
  'problem.git': ['El repositorio no se puede leer', 'The repository cannot be read'],
  'problem.nested': ['Está dentro de otro repositorio, y la historia no es suya', 'It is inside another repository, whose history is not its own'],
  'problem.left': ['Es muy grande y una parte se ha dejado fuera', 'It is very large and a part was left out'],
  'problem.features': ['La lista de funcionalidades no se puede leer', 'The list of features cannot be read'],
  'problem.history': ['La historia no se puede leer', 'The history cannot be read'],
  'problem.approvals': ['Las fechas de las aprobaciones no se pueden leer', 'The dates of the approvals cannot be read'],
  'problem.verifications': ['Las verificaciones no se pueden leer', 'The verifications cannot be read'],
  'problem.changes': ['Los cambios sin commit no se pueden leer', 'The uncommitted changes cannot be read'],
  'problem.log': ['El registro de actividad no se puede leer', 'The activity log cannot be read'],
  'problem.spec': ['Alguna spec no se puede leer', 'A spec cannot be read'],
  'problem.clis': ['Los hooks de los agentes no se pueden leer', 'The hooks of the agents cannot be read'],
  'problem.more': ['y {n} problema[|s] más', 'and {n} more problem[|s]'],
};

const LANGUAGES = ['es', 'en']; // in the order of each pair of texts
/** The first language of the browser that the page has; English without one. */
export const LANGUAGE = (navigator.languages || [navigator.language]).map((one) => one.slice(0, 2).toLowerCase()).find((one) => LANGUAGES.includes(one)) || 'en';

const WORDS = {};
/** Adds words, each `key: [Spanish, English]`. */
export const learn = (...all) => all.flatMap(Object.entries).forEach(([key, said]) => { WORDS[key] = said[LANGUAGES.indexOf(LANGUAGE)]; });
learn(TEXT, READ, NOW, MODULES, ACT, REASONS, ADD, DECIDE);
const number = new Intl.NumberFormat(LANGUAGE, { maximumFractionDigits: 1 });
const ago = new Intl.RelativeTimeFormat(LANGUAGE, { numeric: 'auto', style: 'short' });
const hour = new Intl.DateTimeFormat(LANGUAGE, { hour: '2-digit', minute: '2-digit' });
/** A day with these parts, and with its year when it is not the present one. */
const days = (parts) => {
  const [near, far] = [{}, { year: 'numeric' }].map((more) => new Intl.DateTimeFormat(LANGUAGE, { ...parts, ...more }));
  return (at) => {
    const when = new Date(at * 1000);
    return (when.getFullYear() === new Date(Date.now()).getFullYear() ? near : far).format(when);
  };
};
const STEPS = [['day', 86400], ['hour', 3600], ['minute', 60]];

/** Whether there are words for a key whose end came from a project. */
export const has = (key) => Object.hasOwn(WORDS, key);

export const say = (key, values = {}) => WORDS[key].replace(/\[(.*?)\|(.*?)\]/g, values.n === 1 ? '$1' : '$2').replace(/\{(\w+)\}/g, (_, name) =>
  typeof values[name] === 'number' ? number.format(values[name]) : values[name]);

/** The words of a key for a number of things. */
export const count = (key, n, values) => say(key, { n, ...values });

/** How long ago a moment was, in the largest unit that fits. Times are seconds since 1970. */
export function since(at, now) {
  if (at === null) return say('waiting.undated');
  const passed = Math.max(0, now - at);
  const [unit, size] = STEPS.find(([, seconds]) => passed >= seconds) || ['second', Infinity];
  return ago.format(-Math.floor(passed / size) || 0, unit);
}

/** A length that has ended. */
export const length = (seconds) => (seconds < 60 ? `${number.format(seconds)} s`
  : seconds < 3600 ? `${number.format(seconds / 60)} min` : `${number.format(seconds / 3600)} h`);

/** A length that is still running, as a clock. */
export function clock(seconds) {
  const whole = Math.max(0, Math.floor(seconds));
  const pair = (value) => String(value % 60).padStart(2, '0');
  return whole < 3600 ? `${Math.floor(whole / 60)}:${pair(whole)}` : `${Math.floor(whole / 3600)}:${pair(Math.floor(whole / 60))}:${pair(whole)}`;
}

export const timeOf = (at) => hour.format(new Date(at * 1000));
export const dayOf = days({ weekday: 'short', day: 'numeric', month: 'short' });
export const dateOf = days({ day: 'numeric', month: 'short' });
export const momentOf = (at) => `${dayOf(at)}, ${timeOf(at)}`;
