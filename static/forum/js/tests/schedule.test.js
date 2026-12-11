const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '..', 'schedule.js'), 'utf8');

function openSchedule(today, tomorrow, { weekDate, tomorrowTitle = "Tomorrow's Schedule" } = {}) {
    const ids = [
        'schedule-date-picker', 'prev-day', 'next-day', 'daily-schedule',
        'schedule-title', 'schedule-badges'
    ];
    const elements = Object.fromEntries(ids.map(id => [id, {
        value: '',
        innerHTML: '',
        textContent: id === 'schedule-title' ? "Tomorrow's Schedule" : '',
        defaultValue: today,
        dataset: { tomorrow, tomorrowTitle },
        listeners: {},
        addEventListener(type, handler) { this.listeners[type] = handler; }
    }]));
    const weekList = { dataset: { weekDate }, innerHTML: '' };
    const weekBadges = { innerHTML: '' };
    const requests = [];
    const document = {
        getElementById(id) { return elements[id]; },
        querySelectorAll() { return weekDate ? [weekList] : []; },
        querySelector() { return weekBadges; },
        addEventListener(type, handler) {
            if (type === 'DOMContentLoaded') handler();
        }
    };
    vm.runInNewContext(source, {
        document,
        Date,
        WeakMap,
        Intl,
        Object,
        console,
        fetch(url) {
            return new Promise(resolve => requests.push({ url, resolve }));
        }
    });
    return { elements, requests, weekList };
}

async function resolveSchedule(request, block, date) {
    request.resolve({
        ok: true,
        async json() {
            return { success: true, data: {
                date,
                schedule: [{ block, time: '8:20-9:30' }]
            } };
        }
    });
    await new Promise(resolve => setImmediate(resolve));
}

test('late responses cannot replace the selected schedule', async () => {
    const { elements, requests } = openSchedule('2026-10-05', '2026-10-06');
    const picker = elements['schedule-date-picker'];
    picker.value = '2026-10-07';
    picker.listeners.change.call(picker);
    picker.value = '2026-10-08';
    picker.listeners.change.call(picker);

    await resolveSchedule(requests[2], 'Thursday', 'Thu, Oct 8');
    await resolveSchedule(requests[1], 'Wednesday', 'Wed, Oct 7');

    assert.match(elements['daily-schedule'].innerHTML, /Thursday/);
    assert.doesNotMatch(elements['daily-schedule'].innerHTML, /Wednesday/);
});

test('the daily and weekly cards share a pending request for today', async () => {
    const today = '2026-10-05';
    const { elements, requests, weekList } = openSchedule(today, '2026-10-06', { weekDate: today });
    assert.equal(requests.length, 1);
    assert.equal(requests[0].url, '/schedules/daily/2026-10-05/');
    assert.equal(elements['schedule-title'].textContent, "Today's Schedule");

    await resolveSchedule(requests[0], 'Monday', 'Mon, Oct 5');
    assert.match(weekList.innerHTML, /Monday/);
    assert.match(elements['daily-schedule'].innerHTML, /Monday/);
});

test('a weekly response cannot change the daily card heading after navigation', async () => {
    const today = '2026-10-05';
    const { elements, requests, weekList } = openSchedule(today, '2026-10-06', { weekDate: today });
    elements['next-day'].listeners.click();
    await resolveSchedule(requests[1], 'Tuesday', 'Tue, Oct 6');
    await resolveSchedule(requests[0], 'Monday', 'Mon, Oct 5');
    assert.equal(elements['schedule-title'].textContent, "Tomorrow's Schedule");
    assert.match(elements['daily-schedule'].innerHTML, /Tuesday/);
    assert.match(weekList.innerHTML, /Monday/);
});

test('the next school day after Friday keeps the Monday heading', async () => {
    const { elements, requests } = openSchedule('2026-12-11', '2026-12-14', {
        tomorrowTitle: "Monday's Schedule"
    });
    for (let i = 0; i < 3; i++) elements['next-day'].listeners.click();
    await resolveSchedule(requests[3], 'Monday', 'Mon, Dec 14');
    assert.equal(elements['schedule-title'].textContent, "Monday's Schedule");
});

test('arrows advance calendar dates across daylight saving changes', () => {
    const { elements } = openSchedule('2026-03-08', '2026-03-09');
    const picker = elements['schedule-date-picker'];
    picker.value = '2026-03-08';
    elements['next-day'].listeners.click();
    assert.equal(picker.value, '2026-03-09');
    elements['prev-day'].listeners.click();
    assert.equal(picker.value, '2026-03-08');
});
