import assert from 'node:assert/strict';
import { test } from 'node:test';

import { allowPermission, asMember, bridgePath, externalFor, isOwnPage, siteOrigin } from '../lib/rules.js';

const SITE = 'https://universalbicycle.team';

test('the site is https, or a developer\'s own on this computer', () => {
  assert.equal(siteOrigin('https://universalbicycle.team/'), SITE);
  assert.equal(siteOrigin('http://127.0.0.1:8000'), 'http://127.0.0.1:8000');
  assert.throws(() => siteOrigin('http://universalbicycle.team'));
  assert.throws(() => siteOrigin('file:///etc'));
});

test('the bridge calls the virtual ride API and nothing else', () => {
  for (const path of ['/api/v1/virtual-ride/me', '/api/v1/virtual-ride/rides?limit=30', '/api/v1/virtual-ride/groups/12/enter',
    '/api/v1/virtual-ride/rides/5/intervals', '/api/v1/virtual-ride/presence?group=3&since=2026-12-12T01%3A00'])
    assert.equal(bridgePath(path), path, path);
  for (const path of ['/api/v1/virtual-ride/../accounts/', '/api/v1/virtual-ride/%2e%2e/accounts', '/api/v1/virtual-ride/a%2fb',
    '/api/v1/accounts/me', 'https://evil.example/api/v1/virtual-ride/me', '//evil.example/api/v1/virtual-ride/me',
    '/api/v1/virtual-ride/me#x', '/api/v1/virtual-ride\\me', '/api/v1/virtual-ride/me?next=%2E%2E', '/api/v1/virtual-rideX/me',
    '/api/v1/virtual-ride/me/../../x', '', null, 42])
    assert.equal(bridgePath(path), null, String(path));
});

test('the window loads the app\'s own page only', () => {
  assert.equal(isOwnPage('app://trainer/virtual-ride.html?lang=kk'), true);
  assert.equal(isOwnPage('app://trainer/virtual-ride/js/boot.js'), false);
  assert.equal(isOwnPage('https://universalbicycle.team/ru/'), false);
});

test('a link goes to the system browser: the site\'s pages and a few hosts', () => {
  assert.equal(externalFor('app://trainer/ru/accounts/login/?next=%2F', SITE), SITE + '/ru/accounts/login/?next=%2F');
  assert.equal(externalFor('https://universalbicycle.team/kk/calendar/', SITE), 'https://universalbicycle.team/kk/calendar/');
  assert.equal(externalFor('https://www.strava.com/activities/1', SITE), 'https://www.strava.com/activities/1');
  assert.equal(externalFor('https://discord.gg/abc', SITE), 'https://discord.gg/abc');
  for (const address of ['app://trainer/virtual-ride.html', 'http://universalbicycle.team/', 'https://evil.example/',
    'https://universalbicycle.team.evil.example/', 'file:///etc/passwd', 'javascript:alert(1)', 'not an address'])
    assert.equal(externalFor(address, SITE), null, address);
});

test('a link acting as the member goes through the site\'s check of the browser\'s session; any other as it is', () => {
  const open = asMember(`${SITE}/kk/virtual-ride/strava/connect/?next=%2F`, SITE, 7);
  const url = new URL(open);
  assert.equal(url.pathname, '/kk/virtual-ride/app/open/');
  assert.equal(url.searchParams.get('next'), '/kk/virtual-ride/strava/connect/?next=%2F');
  assert.equal(url.searchParams.get('member'), '7');
  assert.match(new URL(asMember(`${SITE}/ru/accounts/profile/#services`, SITE, 7)).pathname, /app\/open/);
  assert.match(new URL(asMember(`${SITE}/en/calendar/12/register/`, SITE, 7)).pathname, /app\/open/);
  assert.equal(asMember(`${SITE}/ru/calendar/12/`, SITE, 7), `${SITE}/ru/calendar/12/`);
  // a ride gathered from what the app typed is the member's too: a family's browser may be signed in as another
  const gathered = new URL(asMember(`${SITE}/ru/virtual-ride/?gather=%7B%22kind%22%3A%22race%22%7D`, SITE, 7));
  assert.deepEqual([gathered.pathname, gathered.searchParams.get('next')], ['/ru/virtual-ride/app/open/', '/ru/virtual-ride/?gather=%7B%22kind%22%3A%22race%22%7D']);
  assert.equal(asMember('https://www.strava.com/activities/1', SITE, 7), 'https://www.strava.com/activities/1');
});

test('devices, full screen and the screen kept awake are allowed to the app\'s page; nothing else', () => {
  for (const permission of ['bluetooth', 'usb', 'serial', 'hid', 'fullscreen', 'screen-wake-lock'])
    assert.equal(allowPermission(permission, 'app://trainer'), true, permission);
  for (const permission of ['media', 'geolocation', 'notifications', 'display-capture', 'midi', 'openExternal'])
    assert.equal(allowPermission(permission, 'app://trainer'), false, permission);
  assert.equal(allowPermission('usb', 'https://evil.example'), false);
});
