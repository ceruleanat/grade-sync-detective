// grade-sync-detective/static/app.js
const START = JSON.parse(document.getElementById('start').textContent);
const STATUS = { delivered: 'Delivered', ready: 'Ready to sync', waiting: 'Not graded', blocked: 'Blocked' };
const RESULT = { pass: 'Passed', fail: 'Stopped here', wait: 'Waiting', skipped: 'Not reached' };
const MARK = { pass: '✓', fail: '✕', wait: '…', skipped: '' };

// The visitor's whole session. It lives only in this tab, so a refresh clears it.
let edits = [];
let view = START;
let selected = 'theo';
let queue = Promise.resolve();
let pointerUp = Promise.resolve();
// The field in use, by name. Entering the next field starts before the last one's change event.
let editing = null;
let latest = null;

const byId = (id) => document.getElementById(id);

function el(tag, props = {}, ...children) {
    const node = document.createElement(tag);
    for (const [name, value] of Object.entries(props)) {
        if (name.startsWith('on')) node.addEventListener(name.slice(2), value);
        else if (value === true) node.setAttribute(name, '');
        else if (value !== false && value != null) node.setAttribute(name, value);
    }
    node.append(...children.filter((child) => child != null));
    return node;
}

function say(text, bad = false) {
    byId('message').textContent = text;
    byId('message').classList.toggle('bad', bad);
}

// A redraw between press and release would remove the button being clicked, so redraws wait for the release.
document.addEventListener('pointerdown', (event) => {
    // A picker's own menu can swallow the release, and `editing` already guards it.
    if (event.button !== 0 || event.target.closest('select')) return;
    pointerUp = new Promise((done) => {
        const release = () => setTimeout(done, 0);
        document.addEventListener('pointerup', release, { once: true });
        document.addEventListener('pointercancel', release, { once: true });
    });
}, true);

function enqueue(action, work) {
    const mine = { action };
    latest = mine;
    queue = queue.then(work).then(() => { if (latest === mine) latest = null; });
}

function change(edit, done) {
    enqueue(`${edit.type} ${edit.student}`, async () => {
        const next = [...edits, edit];
        try {
            const response = await fetch('/demo/render', {
                method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(next),
            });
            const reply = await response.json();
            if (response.ok) {
                edits = next;
                view = reply;
                say(done(reply));
            } else {
                say(reply.error, true);
            }
        } catch {
            say("The demo couldn't be reached. Check your connection and try again.", true);
        }
        await pointerUp;
        draw();
    });
}

// The rest of a double click is dropped, and so is a repeat of the newest action while it is still pending.
function press(event, edit, done) {
    if (latest?.action === `${edit.type} ${edit.student}` || event.detail > 1) return;
    change(edit, done);
}

function startOver() {
    enqueue('reset', () => {
        edits = [];
        view = START;
        say('Back to the starting school.');
        draw();
    });
}

function runSync(event) {
    press(event, { type: 'sync' }, (reply) => {
        const sent = reply.runs[0].lines.filter((line) => line.sent).length;
        const stopped = reply.runs[0].lines.length - sent;
        return `Sync finished: ${sent} delivered, ${stopped} stopped.`;
    });
}

function setField(student, field, value) {
    change({ type: 'set', student: student.id, field, value }, () => `Gradebook updated for ${student.name}.`);
}

function drawRoster() {
    const arrived = view.students.filter((student) => student.status === 'delivered').length;
    byId('summary').textContent = `${arrived} of ${view.students.length} grades are up to date.`;
    byId('students').replaceChildren(...view.students.map((student) => el('button', {
        type: 'button', id: `student-${student.id}`, class: 'student',
        'aria-pressed': String(student.id === selected),
        onclick: () => {
            selected = student.id;
            say('');
            draw();
            if (window.matchMedia('(max-width: 800px)').matches) byId('case').scrollIntoView({ block: 'start' });
        },
    }, el('span', {}, student.name), el('span', { class: `badge ${student.status}` }, STATUS[student.status]))));
}

function finish(field) {
    if (editing !== field) return false;
    editing = null;
    return true;
}

function leave(field) {
    if (finish(field)) pointerUp.then(draw);
}

function picker(student, field, label) {
    const options = view.choices[field].map((value) => el('option', {
        value, selected: value === student.gradebook[field],
    }, value));
    return el('select', {
        id: `field-${field}`, 'aria-label': label, onblur: () => leave(field),
        onpointerdown: () => { editing = field; },
        onkeydown: (event) => { if (event.key !== 'Tab') editing = field; },
        onchange: (event) => {
            finish(field);
            setField(student, field, event.target.value);
        },
    }, ...options);
}

function box(student, field, label, read) {
    const value = student.gradebook[field];
    return el('input', {
        id: `field-${field}`, 'aria-label': label, inputmode: field === 'score' ? 'decimal' : 'numeric',
        autocomplete: 'off', value: value ?? '', placeholder: 'none',
        onblur: () => leave(field),
        oninput: () => {
            editing = field;
            say('');
        },
        onchange: (event) => {
            finish(field);
            setField(student, field, read(event.target.value.trim()));
        },
    });
}

function readScore(text) {
    if (text === '') return null;
    return Number.isFinite(Number(text)) ? Number(text) : text;
}

function compareRow(name, input, inRecords, id) {
    return el('tr', {}, el('th', { scope: 'row' }, name), el('td', {}, input),
        el('td', { id }, inRecords == null ? '—' : String(inRecords)));
}

function drawCase() {
    const student = view.students.find((each) => each.id === selected);
    const { gradebook, records } = student;
    const checks = student.checks.map((check) => el('li', { class: `check ${check.result}` },
        el('span', { class: 'mark', 'aria-hidden': 'true' }, MARK[check.result]),
        el('div', {},
            el('h3', {}, check.name, el('span', { class: 'result' }, RESULT[check.result])),
            check.result === 'skipped' ? null : el('p', {}, check.text),
            check.result === 'fail' ? el('button', {
                type: 'button', id: 'fix', class: 'main',
                onclick: (event) => press(event, { type: 'fix', student: student.id },
                    () => `Fixed for ${student.name}. Run the sync to send the grade.`),
            }, student.fix) : null,
            check.id === 'delivered' && student.status === 'ready' ? el('button', {
                type: 'button', id: 'sync-here', class: 'main', onclick: runSync,
            }, 'Run the sync') : null)));

    byId('case').replaceChildren(
        el('h2', { id: 'case-title' }, student.name),
        el('ol', { class: 'checks', 'aria-label': "The grade's path to student records" }, ...checks),
        el('h3', { class: 'compare-title' }, 'Compare the two systems'),
        el('p', { class: 'hint' }, 'Change anything in the gradebook to fix it yourself, or break it on purpose.'),
        el('table', {},
            el('thead', {}, el('tr', {}, el('td'), el('th', { scope: 'col' }, 'Gradebook'),
                el('th', { scope: 'col' }, 'Student records'))),
            el('tbody', {},
                compareRow('Student number', box(student, 'number', 'Student number in the gradebook', (text) => text),
                    records.number),
                compareRow('Section', picker(student, 'section', 'Section in the gradebook'), records.section),
                compareRow('Enrollment', picker(student, 'state', 'Enrollment in the gradebook')),
                compareRow('Grade', box(student, 'score', 'Grade in the gradebook', readScore),
                    records.score ?? 'None yet', 'records-score'),
                compareRow('Grade sent as', picker(student, 'format', 'How the grade is sent')),
                compareRow('Enrolled by', gradebook.added_by === 'hand' ? 'Hand' : 'Sync'))),
    );
}

function drawRuns() {
    const newest = view.runs[0].number;
    byId('runs').replaceChildren(...view.runs.map((run) => {
        const sent = run.lines.filter((line) => line.sent).length;
        return el('li', {}, el('details', { open: run.number === newest },
            el('summary', {}, `Sync ${run.number}`,
                el('span', {}, `${sent} delivered, ${run.lines.length - sent} stopped`)),
            run.lines.length
                ? el('ul', {}, ...run.lines.map((line) => el('li', { class: line.sent ? 'sent' : 'stopped' },
                    el('strong', {}, line.student), ` ${line.text}`)))
                : el('p', {}, 'Every grade was already up to date.')));
    }));
}

function draw() {
    const active = document.activeElement;
    const focused = active?.id;
    const selection = active?.matches('#case input') ? [active.selectionStart, active.selectionEnd] : null;
    drawRoster();
    // A field in use is left alone; it redraws once the change is entered or the field is left.
    if (!editing) drawCase();
    drawRuns();
    if (focused && document.activeElement?.id !== focused) {
        (byId(focused) || byId('sync')).focus({ preventScroll: true });
        if (selection) {
            byId(focused)?.setSelectionRange(...selection);
            byId(focused)?.scrollIntoView({ block: 'nearest' });
        }
    }
}

byId('sync').addEventListener('click', runSync);
byId('reset').addEventListener('click', startOver);
// Some browsers bring the old page back on Back; reload so the demo starts fresh.
window.addEventListener('pageshow', (event) => { if (event.persisted) window.location.reload(); });
draw();
