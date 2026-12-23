<?php
/*
 * Workplace unterwegs: Briefkasten auf dem eigenen Webspace (ab 2.0.70).
 *
 * Das Skript speichert nur verschlüsselte Pakete. Der Schlüssel liegt auf dem PC und auf dem gekoppelten Handy,
 * nie hier. Anmeldung am Handy per Passkey (WebAuthn), am PC mit einem langen Zugangsschlüssel, dessen Prüfwert
 * Workplace in konfig.php schreibt. Ohne konfig.php antwortet das Skript nur „nicht eingerichtet“.
 *
 * Ablage im Ordner daten/ (per .htaccess gesperrt):
 *   geraete.json            Geräte, Passkeys (öffentliche Schlüssel) und Tresore (Geräteschlüssel, nur per Face ID lesbar)
 *   koppeln/<slot>.json     offene Kopplungen, 15 Minuten gültig, höchstens 5 Versuche
 *   proben/<id>.json        Anmelde-Herausforderungen, 3 Minuten gültig
 *   sitzungen/<hash>.json   Sitzungen der Handys, 12 Stunden gültig
 *   spiegel/<geraet>.bin    verschlüsselte Tagesansicht vom PC
 *   eingang/<geraet>/*.bin  verschlüsselte Diktate und Antworten vom Handy
 *   sperre/<hash>.json      Fehlversuche je Adresse
 */

declare(strict_types=1);

const WU_VERSION = 1;
const SITZUNG_S = 43200;          // 12 Stunden
const KOPPELN_S = 900;            // 15 Minuten
const PROBE_S = 180;
const MAX_PAKET = 16 * 1024 * 1024;   // Base64 eines Diktats mit Ton (etwa 11 MB Ton)
const MAX_EINGANG = 200;          // Pakete je Gerät, bis der PC abholt
const MAX_FEHLER = 10;            // Fehlversuche je Adresse in 15 Minuten

header('Content-Type: application/json; charset=utf-8');
header('Cache-Control: no-store');
header('X-Content-Type-Options: nosniff');
header('Referrer-Policy: no-referrer');
header('X-Robots-Tag: noindex, nofollow');

$DIR = __DIR__ . '/daten';
$KONFIG = is_file(__DIR__ . '/konfig.php') ? (include __DIR__ . '/konfig.php') : null;

function antwort(array $d, int $code = 200): void {
    http_response_code($code);
    echo json_encode($d, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES);
    exit;
}

function fehler(string $text, int $code = 400): void {
    antwort(['ok' => false, 'fehler' => $text], $code);
}

function b64u_dec(string $s): string {
    $s = strtr($s, '-_', '+/');
    $r = base64_decode($s . str_repeat('=', (4 - strlen($s) % 4) % 4), true);
    if ($r === false) fehler('Ungültige Kodierung');
    return $r;
}

function b64u_enc(string $s): string {
    return rtrim(strtr(base64_encode($s), '+/', '-_'), '=');
}

function zufall(int $n = 32): string {
    return b64u_enc(random_bytes($n));
}

function pfad(string ...$teile): string {
    global $DIR;
    foreach ($teile as $t) {
        if (!preg_match('/^[A-Za-z0-9_-]{1,96}(\.(json|bin))?$/', $t)) fehler('Ungültiger Name');
    }
    return $DIR . '/' . implode('/', $teile);
}

function lies(string $p) {
    if (!is_file($p)) return null;
    $t = file_get_contents($p);
    return $t === false ? null : json_decode($t, true);
}

function schreib(string $p, $daten, bool $roh = false): void {
    $d = dirname($p);
    if (!is_dir($d)) mkdir($d, 0700, true);
    $tmp = $p . '.' . bin2hex(random_bytes(4)) . '.tmp';
    file_put_contents($tmp, $roh ? $daten : json_encode($daten, JSON_UNESCAPED_UNICODE | JSON_UNESCAPED_SLASHES), LOCK_EX);
    rename($tmp, $p);
}

/* geraete.json unter Sperre ändern */
function geraete_aendern(callable $fn) {
    $p = pfad('geraete.json');
    if (!is_dir(dirname($p))) mkdir(dirname($p), 0700, true);
    $h = fopen($p . '.lock', 'c');
    flock($h, LOCK_EX);
    $g = lies($p) ?: ['geraete' => []];
    $r = $fn($g);
    schreib($p, $g);
    flock($h, LOCK_UN);
    fclose($h);
    return $r;
}

function geraete(): array {
    return lies(pfad('geraete.json')) ?: ['geraete' => []];
}

function eingabe(): array {
    $roh = file_get_contents('php://input', false, null, 0, MAX_PAKET + 4096);
    if ($roh === '' || $roh === false) return [];
    $j = json_decode($roh, true);
    if (!is_array($j)) fehler('Ungültige Anfrage');
    return $j;
}

function adresse_hash(): string {
    return substr(hash('sha256', 'wu-sperre|' . ($_SERVER['REMOTE_ADDR'] ?? '')), 0, 32);
}

function sperre_pruefen(): void {
    $s = lies(pfad('sperre', adresse_hash() . '.json'));
    if ($s && ($s['bis'] ?? 0) > time() && ($s['n'] ?? 0) >= MAX_FEHLER) fehler('Zu viele Versuche. Bitte in 15 Minuten erneut.', 429);
}

function sperre_zaehlen(): void {
    $p = pfad('sperre', adresse_hash() . '.json');
    $s = lies($p);
    if (!$s || ($s['bis'] ?? 0) < time()) $s = ['n' => 0, 'bis' => time() + 900];
    $s['n']++;
    schreib($p, $s);
}

function aufraeumen(): void {
    global $DIR;
    if (random_int(1, 20) !== 1) return;
    $grenzen = ['koppeln' => KOPPELN_S, 'proben' => PROBE_S, 'sitzungen' => SITZUNG_S, 'sperre' => 900];
    foreach ($grenzen as $ordner => $s) {
        foreach (glob($DIR . '/' . $ordner . '/*.json') ?: [] as $f) {
            if (filemtime($f) < time() - $s - 60) @unlink($f);
        }
    }
}

/* ------------------------------------------------------------ Grundprüfungen */

if (!$KONFIG || empty($KONFIG['pc_pruefwert']) || empty($KONFIG['host'])) {
    antwort(['ok' => false, 'eingerichtet' => false, 'fehler' => 'Nicht eingerichtet: konfig.php fehlt. In Workplace unter Einstellungen › Handy das Webspace-Paket erstellen und hochladen.'], 503);
}
$HOST = strtolower((string)$KONFIG['host']);
if (strtolower($_SERVER['HTTP_HOST'] ?? '') !== $HOST) fehler('Falsche Adresse', 403);
if (empty($_SERVER['HTTPS']) || $_SERVER['HTTPS'] === 'off') {
    if (($_SERVER['HTTP_X_FORWARDED_PROTO'] ?? '') !== 'https') fehler('Nur über https', 403);
}
$ORIGIN = 'https://' . $HOST;
$RPID = preg_replace('/:\d+$/', '', $HOST);      // Passkeys gelten für den Namen ohne Port
if (!is_dir($DIR)) mkdir($DIR, 0700, true);

$a = (string)($_GET['a'] ?? '');
$POST = $_SERVER['REQUEST_METHOD'] === 'POST';
if ($POST) {
    // Schutz gegen Anfragen fremder Seiten: eigener Kopf erzwingt eine Vorabprüfung, die hier nie erlaubt wird
    if (($_SERVER['HTTP_X_WORKPLACE'] ?? '') !== '1') fehler('Fehlende Kennung', 403);
    $o = $_SERVER['HTTP_ORIGIN'] ?? '';
    if ($o !== '' && $o !== $ORIGIN && strpos($a, 'pc_') !== 0) fehler('Fremde Herkunft', 403);
}
aufraeumen();

/* ------------------------------------------------------------ CBOR (nur was WebAuthn braucht) */

function cbor_lies(string $b, int &$i) {
    if ($i >= strlen($b)) throw new Exception('CBOR zu kurz');
    $k = ord($b[$i++]);
    $typ = $k >> 5;
    $info = $k & 31;
    if ($info < 24) $n = $info;
    elseif ($info === 24) { $n = ord($b[$i]); $i += 1; }
    elseif ($info === 25) { $n = unpack('n', substr($b, $i, 2))[1]; $i += 2; }
    elseif ($info === 26) { $n = unpack('N', substr($b, $i, 4))[1]; $i += 4; }
    elseif ($info === 27) { $n = unpack('J', substr($b, $i, 8))[1]; $i += 8; }
    else throw new Exception('CBOR-Länge nicht unterstützt');
    switch ($typ) {
        case 0: return $n;
        case 1: return -1 - $n;
        case 2: $v = substr($b, $i, $n); $i += $n; return ['bytes' => $v];
        case 3: $v = substr($b, $i, $n); $i += $n; return $v;
        case 4: $l = []; for ($j = 0; $j < $n; $j++) $l[] = cbor_lies($b, $i); return $l;
        case 5: $m = []; for ($j = 0; $j < $n; $j++) { $key = cbor_lies($b, $i); $m[is_array($key) ? 'b' : $key] = cbor_lies($b, $i); } return $m;
        case 7: return $info === 20 ? false : ($info === 21 ? true : null);
    }
    throw new Exception('CBOR-Typ nicht unterstützt');
}

function bytes($v): string {
    if (!is_array($v) || !isset($v['bytes'])) throw new Exception('Bytes erwartet');
    return $v['bytes'];
}

/* DER-Hilfen für den öffentlichen Schlüssel */
function der_len(int $n): string {
    if ($n < 128) return chr($n);
    $s = ltrim(pack('N', $n), "\0");
    return chr(0x80 | strlen($s)) . $s;
}
function der(int $tag, string $inhalt): string { return chr($tag) . der_len(strlen($inhalt)) . $inhalt; }
function der_int(string $b): string { $b = ltrim($b, "\0"); if ($b === '' || ord($b[0]) & 0x80) $b = "\0" . $b; return der(0x02, $b); }

function cose_pem(array $k): array {
    $kty = $k[1] ?? null;
    $alg = $k[3] ?? null;
    if ($kty === 2 && $alg === -7 && ($k[-1] ?? null) === 1) {
        $x = bytes($k[-2]); $y = bytes($k[-3]);
        if (strlen($x) !== 32 || strlen($y) !== 32) throw new Exception('Schlüssellänge');
        $spki = hex2bin('3059301306072a8648ce3d020106082a8648ce3d030107034200') . "\x04" . $x . $y;
        $a = OPENSSL_ALGO_SHA256;
    } elseif ($kty === 3 && $alg === -257) {
        $n = bytes($k[-1]); $e = bytes($k[-2]);
        $rsa = der(0x30, der_int($n) . der_int($e));
        $spki = der(0x30, der(0x30, hex2bin('06092a864886f70d0101010500')) . der(0x03, "\0" . $rsa));
        $a = OPENSSL_ALGO_SHA256;
    } else {
        throw new Exception('Schlüsselart nicht unterstützt');
    }
    $pem = "-----BEGIN PUBLIC KEY-----\n" . chunk_split(base64_encode($spki), 64, "\n") . "-----END PUBLIC KEY-----\n";
    if (!openssl_pkey_get_public($pem)) throw new Exception('Schlüssel ungültig');
    return [$pem, $alg];
}

function client_data_pruefen(string $cdj, string $typ, string $challenge): void {
    global $ORIGIN;
    $c = json_decode($cdj, true);
    if (!is_array($c) || ($c['type'] ?? '') !== $typ) throw new Exception('Falscher Typ');
    if (!hash_equals($challenge, (string)($c['challenge'] ?? ''))) throw new Exception('Herausforderung passt nicht');
    if (($c['origin'] ?? '') !== $ORIGIN) throw new Exception('Herkunft passt nicht');
}

function auth_data_pruefen(string $ad): int {
    global $RPID;
    if (strlen($ad) < 37) throw new Exception('Authenticator-Daten zu kurz');
    if (!hash_equals(hash('sha256', $RPID, true), substr($ad, 0, 32))) throw new Exception('Adresse passt nicht');
    $flags = ord($ad[32]);
    if (!($flags & 0x01)) throw new Exception('Keine Bestätigung am Gerät');
    if (!($flags & 0x04)) throw new Exception('Keine Entsperrung am Gerät (Face ID, Fingerabdruck oder Code)');
    return $flags;
}

/* ------------------------------------------------------------ Sitzung und PC */

function sitzung_geraet(): string {
    $t = $_COOKIE['wu_s'] ?? '';
    if (!preg_match('/^[A-Za-z0-9_-]{40,60}$/', $t)) fehler('Bitte anmelden', 401);
    $p = pfad('sitzungen', substr(hash('sha256', $t), 0, 48) . '.json');
    $s = lies($p);
    if (!$s || ($s['bis'] ?? 0) < time()) { @unlink($p); fehler('Bitte anmelden', 401); }
    $g = geraete()['geraete'][$s['geraet']] ?? null;
    if (!$g) { @unlink($p); fehler('Gerät abgemeldet', 401); }
    return $s['geraet'];
}

function sitzung_neu(string $geraet): void {
    $t = zufall(36);
    schreib(pfad('sitzungen', substr(hash('sha256', $t), 0, 48) . '.json'), ['geraet' => $geraet, 'bis' => time() + SITZUNG_S]);
    setcookie('wu_s', $t, ['expires' => time() + SITZUNG_S, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Strict']);
}

function pc_pruefen(): void {
    global $KONFIG;
    $h = $_SERVER['HTTP_AUTHORIZATION'] ?? ($_SERVER['REDIRECT_HTTP_AUTHORIZATION'] ?? ($_SERVER['HTTP_X_WORKPLACE_PC'] ?? ''));
    $t = preg_replace('/^Bearer\s+/i', '', (string)$h);
    if ($t === '' || !hash_equals((string)$KONFIG['pc_pruefwert'], hash('sha256', $t))) {
        sperre_zaehlen();
        fehler('PC nicht berechtigt', 401);
    }
}

function geraet_id(string $s): string {
    if (!preg_match('/^[a-f0-9]{16}$/', $s)) fehler('Ungültiges Gerät');
    return $s;
}

/* ------------------------------------------------------------ Aktionen */

try {
    switch ($a) {

    case 'ping':
        antwort(['ok' => true, 'eingerichtet' => true, 'v' => WU_VERSION, 'zeit' => time()]);

    /* ---- PC */

    case 'pc_status':
        sperre_pruefen(); pc_pruefen();
        $g = geraete()['geraete'];
        $liste = [];
        foreach ($g as $id => $x) {
            $n = count(glob(pfad('eingang', $id) . '/*.bin') ?: []);
            $liste[] = ['id' => $id, 'name' => $x['name'], 'seit' => $x['seit'], 'zuletzt' => $x['zuletzt'] ?? 0, 'wartet' => $n, 'tresor' => !empty($x['tresor'])];
        }
        antwort(['ok' => true, 'v' => WU_VERSION, 'geraete' => $liste, 'zeit' => time()]);

    case 'pc_koppeln':
        sperre_pruefen(); pc_pruefen();
        $e = eingabe();
        $slot = (string)($e['slot'] ?? '');
        if (!preg_match('/^[A-Z2-9]{4}$/', $slot)) fehler('Ungültige Kopplung');
        $geraet = geraet_id((string)($e['geraet'] ?? ''));
        $pruef = (string)($e['pruefwert'] ?? '');
        $paket = (string)($e['paket'] ?? '');
        if (!preg_match('/^[a-f0-9]{64}$/', $pruef) || strlen($paket) > 4096 || $paket === '') fehler('Ungültige Kopplung');
        schreib(pfad('koppeln', $slot . '.json'), ['geraet' => $geraet, 'name' => mb_substr((string)($e['name'] ?? 'Handy'), 0, 60),
            'pruefwert' => $pruef, 'paket' => $paket, 'bis' => time() + KOPPELN_S, 'versuche' => 0]);
        antwort(['ok' => true, 'bis' => time() + KOPPELN_S]);

    case 'pc_spiegel':
        sperre_pruefen(); pc_pruefen();
        $e = eingabe();
        $geraet = geraet_id((string)($e['geraet'] ?? ''));
        if (!isset(geraete()['geraete'][$geraet])) fehler('Gerät unbekannt', 404);
        $blob = (string)($e['paket'] ?? '');
        if ($blob === '' || strlen($blob) > 2 * 1024 * 1024) fehler('Paket fehlt oder zu groß');
        schreib(pfad('spiegel', $geraet . '.bin'), $blob, true);
        antwort(['ok' => true]);

    case 'pc_eingang':
        sperre_pruefen(); pc_pruefen();
        $out = [];
        foreach (glob($GLOBALS['DIR'] . '/eingang/*', GLOB_ONLYDIR) ?: [] as $d) {
            $id = basename($d);
            if (!preg_match('/^[a-f0-9]{16}$/', $id)) continue;
            foreach (glob($d . '/*.bin') ?: [] as $f) {
                $out[] = ['geraet' => $id, 'id' => basename($f, '.bin'), 'groesse' => filesize($f)];
            }
        }
        antwort(['ok' => true, 'pakete' => array_slice($out, 0, 50)]);

    case 'pc_holen':
        sperre_pruefen(); pc_pruefen();
        $e = eingabe();
        $f = pfad('eingang', geraet_id((string)($e['geraet'] ?? '')), (string)($e['id'] ?? '') . '.bin');
        if (!is_file($f)) fehler('Nicht gefunden', 404);
        antwort(['ok' => true, 'paket' => file_get_contents($f)]);

    case 'pc_quittung':
        sperre_pruefen(); pc_pruefen();
        $e = eingabe();
        $f = pfad('eingang', geraet_id((string)($e['geraet'] ?? '')), (string)($e['id'] ?? '') . '.bin');
        if (is_file($f)) unlink($f);
        antwort(['ok' => true]);

    case 'pc_geraet_weg':
        sperre_pruefen(); pc_pruefen();
        $e = eingabe();
        $geraet = geraet_id((string)($e['geraet'] ?? ''));
        geraete_aendern(function (&$g) use ($geraet) { unset($g['geraete'][$geraet]); });
        @unlink(pfad('spiegel', $geraet . '.bin'));
        foreach (glob(pfad('sitzungen') . '/*.json') ?: [] as $f) {
            $s = lies($f);
            if (($s['geraet'] ?? '') === $geraet) @unlink($f);
        }
        // Noch nicht abgeholte Pakete bleiben liegen, bis der PC sie geholt hat.
        antwort(['ok' => true]);

    /* ---- Handy: Kopplung */

    case 'koppeln_holen':
        if (!$POST) fehler('POST erwartet', 405);
        sperre_pruefen();
        $e = eingabe();
        $slot = (string)($e['slot'] ?? '');
        if (!preg_match('/^[A-Z2-9]{4}$/', $slot)) { sperre_zaehlen(); fehler('Code ungültig'); }
        $p = pfad('koppeln', $slot . '.json');
        $k = lies($p);
        if (!$k || $k['bis'] < time()) { @unlink($p); sperre_zaehlen(); fehler('Code ungültig oder abgelaufen. Bitte am PC neu koppeln.', 404); }
        if (!hash_equals($k['pruefwert'], hash('sha256', b64u_dec((string)($e['nachweis'] ?? ''))))) {
            $k['versuche']++;
            sperre_zaehlen();
            if ($k['versuche'] >= 5) { @unlink($p); fehler('Zu viele Fehlversuche. Bitte am PC neu koppeln.', 403); }
            schreib($p, $k);
            fehler('Code falsch', 403);
        }
        $k['challenge'] = zufall(32);
        schreib($p, $k);
        antwort(['ok' => true, 'paket' => $k['paket'], 'geraet' => $k['geraet'], 'name' => $k['name'], 'challenge' => $k['challenge'],
                 'rp' => $GLOBALS['RPID']]);

    case 'koppeln_fertig':
        if (!$POST) fehler('POST erwartet', 405);
        sperre_pruefen();
        $e = eingabe();
        $slot = (string)($e['slot'] ?? '');
        if (!preg_match('/^[A-Z2-9]{4}$/', $slot)) fehler('Code ungültig');
        $p = pfad('koppeln', $slot . '.json');
        $k = lies($p);
        if (!$k || $k['bis'] < time() || empty($k['challenge'])) { sperre_zaehlen(); fehler('Kopplung abgelaufen. Bitte am PC neu koppeln.', 404); }
        if (!hash_equals($k['pruefwert'], hash('sha256', b64u_dec((string)($e['nachweis'] ?? ''))))) { sperre_zaehlen(); fehler('Code falsch', 403); }
        $cdj = b64u_dec((string)($e['clientData'] ?? ''));
        client_data_pruefen($cdj, 'webauthn.create', $k['challenge']);
        $j = 0;
        $att = cbor_lies(b64u_dec((string)($e['attestation'] ?? '')), $j);
        $ad = bytes($att['authData'] ?? null);
        $flags = auth_data_pruefen($ad);
        if (!($flags & 0x40)) throw new Exception('Kein Schlüssel in der Antwort');
        $off = 37 + 16;
        $len = unpack('n', substr($ad, $off, 2))[1];
        $cred = substr($ad, $off + 2, $len);
        $j = $off + 2 + $len;
        $cose = cbor_lies($ad, $j);
        [$pem, $alg] = cose_pem($cose);
        $geraet = $k['geraet'];
        geraete_aendern(function (&$g) use ($geraet, $k, $cred, $pem, $alg, $ad) {
            $g['geraete'][$geraet] = ['name' => $k['name'], 'seit' => time(), 'zuletzt' => time(),
                'passkeys' => [['id' => b64u_enc($cred), 'pem' => $pem, 'alg' => $alg, 'zaehler' => unpack('N', substr($ad, 33, 4))[1]]]];
        });
        unlink($p);
        sitzung_neu($geraet);
        antwort(['ok' => true, 'geraet' => $geraet, 'passkey' => b64u_enc($cred)]);

    /* ---- Handy: Anmeldung */

    case 'anmelden_start':
        if (!$POST) fehler('POST erwartet', 405);
        sperre_pruefen();
        $e = eingabe();
        $roh = (string)($e['geraet'] ?? '');
        $id = zufall(18);
        $ch = zufall(32);
        if ($roh === '') {
            // Speicher des Handys leer (z. B. vom System geleert): Passkey selbst sagt, welches Gerät es ist
            schreib(pfad('proben', $id . '.json'), ['geraet' => '', 'challenge' => $ch, 'bis' => time() + PROBE_S]);
            antwort(['ok' => true, 'probe' => $id, 'challenge' => $ch, 'rp' => $GLOBALS['RPID'], 'passkeys' => []]);
        }
        $geraet = geraet_id($roh);
        $g = geraete()['geraete'][$geraet] ?? null;
        if (!$g) fehler('Dieses Handy ist nicht (mehr) gekoppelt. Bitte am PC neu koppeln.', 404);
        schreib(pfad('proben', $id . '.json'), ['geraet' => $geraet, 'challenge' => $ch, 'bis' => time() + PROBE_S]);
        antwort(['ok' => true, 'probe' => $id, 'challenge' => $ch, 'rp' => $GLOBALS['RPID'], 'passkeys' => array_map(fn($x) => $x['id'], $g['passkeys'])]);

    case 'anmelden_fertig':
        if (!$POST) fehler('POST erwartet', 405);
        sperre_pruefen();
        $e = eingabe();
        $pp = pfad('proben', (string)($e['probe'] ?? '') . '.json');
        $pr = lies($pp);
        @unlink($pp);
        if (!$pr || $pr['bis'] < time()) { sperre_zaehlen(); fehler('Anmeldung abgelaufen, bitte erneut.', 401); }
        $cdj = b64u_dec((string)($e['clientData'] ?? ''));
        $ad = b64u_dec((string)($e['authData'] ?? ''));
        $sig = b64u_dec((string)($e['signatur'] ?? ''));
        $cid = (string)($e['passkey'] ?? '');
        try {
            client_data_pruefen($cdj, 'webauthn.get', $pr['challenge']);
            auth_data_pruefen($ad);
        } catch (Exception $ex) { sperre_zaehlen(); throw $ex; }
        $geraet = $pr['geraet'];
        if ($geraet === '') {
            foreach (geraete()['geraete'] as $gid => $x) {
                foreach ($x['passkeys'] ?? [] as $pk) { if (hash_equals($pk['id'], $cid)) $geraet = (string)$gid; }
            }
            if ($geraet === '') { sperre_zaehlen(); fehler('Dieses Handy ist nicht (mehr) gekoppelt. Bitte am PC neu koppeln.', 404); }
        }
        $ok = geraete_aendern(function (&$g) use ($geraet, $cid, $ad, $cdj, $sig) {
            if (!isset($g['geraete'][$geraet])) return 'Gerät abgemeldet';
            foreach ($g['geraete'][$geraet]['passkeys'] as &$pk) {
                if (!hash_equals($pk['id'], $cid)) continue;
                if (openssl_verify($ad . hash('sha256', $cdj, true), $sig, $pk['pem'], OPENSSL_ALGO_SHA256) !== 1) return 'Signatur ungültig';
                $z = unpack('N', substr($ad, 33, 4))[1];
                if ($z !== 0 && $z <= $pk['zaehler']) return 'Zähler ungültig (möglicherweise kopierter Schlüssel)';
                $pk['zaehler'] = $z;
                $g['geraete'][$geraet]['zuletzt'] = time();
                return true;
            }
            return 'Passkey unbekannt';
        });
        if ($ok !== true) { sperre_zaehlen(); fehler($ok, 401); }
        sitzung_neu($geraet);
        $x = geraete()['geraete'][$geraet] ?? [];
        antwort(['ok' => true, 'geraet' => $geraet, 'name' => $x['name'] ?? '', 'tresor' => $x['tresor'] ?? '']);

    case 'tresor':
        // Geräteschlüssel, verschlüsselt mit einem Wert, den nur der Passkey (Face ID) liefert. Der Webspace kann ihn nicht lesen.
        if (!$POST) fehler('POST erwartet', 405);
        $geraet = sitzung_geraet();
        $e = eingabe();
        $t = (string)($e['tresor'] ?? '');
        if (!preg_match('/^[A-Za-z0-9_-]{40,400}$/', $t)) fehler('Ungültiger Tresor');
        geraete_aendern(function (&$g) use ($geraet, $t) { if (isset($g['geraete'][$geraet])) $g['geraete'][$geraet]['tresor'] = $t; });
        antwort(['ok' => true]);

    case 'abmelden':
        $t = $_COOKIE['wu_s'] ?? '';
        if ($t !== '' && preg_match('/^[A-Za-z0-9_-]{40,60}$/', $t)) @unlink(pfad('sitzungen', substr(hash('sha256', $t), 0, 48) . '.json'));
        setcookie('wu_s', '', ['expires' => 1, 'path' => '/', 'secure' => true, 'httponly' => true, 'samesite' => 'Strict']);
        antwort(['ok' => true]);

    /* ---- Handy: Daten */

    case 'spiegel':
        $geraet = sitzung_geraet();
        $f = pfad('spiegel', $geraet . '.bin');
        $n = count(glob(pfad('eingang', $geraet) . '/*.bin') ?: []);
        antwort(['ok' => true, 'paket' => is_file($f) ? file_get_contents($f) : '', 'geaendert' => is_file($f) ? filemtime($f) : 0,
                 'wartet' => $n, 'zeit' => time()]);

    case 'senden':
        if (!$POST) fehler('POST erwartet', 405);
        $geraet = sitzung_geraet();
        $e = eingabe();
        $blob = (string)($e['paket'] ?? '');
        if ($blob === '' || strlen($blob) > MAX_PAKET) fehler('Paket fehlt oder zu groß', 413);
        if (!preg_match('/^[A-Za-z0-9_-]+$/', $blob)) fehler('Ungültiges Paket');
        $d = pfad('eingang', $geraet);
        if (count(glob($d . '/*.bin') ?: []) >= MAX_EINGANG) fehler('Der Briefkasten ist voll. Workplace am PC holt ihn beim nächsten Start ab.', 507);
        $t = microtime(true);
        $id = gmdate('YmdHis', (int)$t) . sprintf('%06d', (int)(($t - floor($t)) * 1e6)) . '-' . bin2hex(random_bytes(4));   // sortiert nach Eingang
        schreib($d . '/' . $id . '.bin', $blob, true);
        antwort(['ok' => true, 'id' => $id]);

    default:
        fehler('Unbekannte Aktion', 404);
    }
} catch (Exception $ex) {
    fehler($ex->getMessage(), 400);
}
