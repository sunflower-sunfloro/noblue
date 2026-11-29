"""The test of noblue.

It builds noblue from noblue.asm, then runs it many times. Each time,
this test plays the parts noblue talks to, and checks what noblue does.

It plays two parts:

- X, the window system. The stand-in listens on a socket and speaks X's
  own words, as much of them as noblue uses. It can also misbehave on
  purpose: refuse, lie about lengths, answer late, or hang up.
- The graphics cards. Linux stops noblue at each of its calls (a Linux
  feature named ptrace), and this test answers the calls meant for a
  card. So a card can show blue, have no table, or break off, as the
  check needs.

The checks, by group:

- The program file: no part of it both written and run.
- The key: the right one picked from a key file of several; keys for
  other computers, other displays and the network passed by; a key for
  any display; odd names, long files, and a file cut short.
- The tables: each one set with red and green as they are and blue all
  0; odd sizes; many screen drivers; several screens; "noblue off". A
  table too big, or past 256 on one screen, is not set, and that is
  said; the rest still are. So too when X refuses a table, a question
  about one screen driver, or one screen's list of them. "noblue off"
  answers 1 if X refused, or a table was not set.
- What was typed: wrong words, and displays that are not plain numbers.
- X misbehaving: each way must end in answer 1, with the reason said,
  and never a crash; X gone or not adding up ends it, with nothing more
  asked of X. A refusal is said, and Linux's check still runs. An
  answer counted as an earlier request's is passed by; one just too
  long for noblue's room is refused, one just fitting is read; a table
  of 1 entry is not set. A welcome cut short is refused; answers that
  come in two parts are read whole.
- noblue version: said, answer 0.
- Never waiting: started with its output closed, its key file a pipe,
  its words going into a full pipe or a stopped terminal. A line lost
  that way is tried again, and said once there is room; so is a line
  whose writing failed. /dev/null is needed only when 0, 1 or 2 is
  closed, and then X's socket gets a number above 2.
- Linux's check: blue found in one entry, the first or the last; no
  table; a table unset, empty, too big, cut, or swapped; settings that
  cannot be listed, or too many; a card that will not answer, cannot
  be opened, or whose name is too long; a list of cards that breaks
  off; X showing more screens than Linux found. Each must answer 1.
  These are also the only checks where noblue answers 0, for cards
  that are truly right. A card that has just gone, or answers "not
  supported", is counted as no screens. A sleeping card is not opened;
  only Linux's exact word for asleep counts.
  And each card, once open, must first be asked to take back its
  master role.
- The watch: it asks X for change notices of every kind it needs, and
  RandR's notices start a new round at once; other notices do not, and
  a round still comes each second. It says each change once (a card
  that starts to fail, and is fine again, too), keeps setting the
  tables after a failure, and ends only when X ends. If X refuses the
  notices, that is said, and the rounds go on. Blue put back between
  two rounds is said; a night light that set its tables once is said
  once, not every second.

Safety: every run of noblue here is given NOBLUE_DRI, a stand-in for
Linux's folder of cards, so it never opens this computer's own cards,
or reads Linux's files about them. Every run is given NOBLUE_SOCKET
too, so it never reaches this computer's own X. In the runs with
stand-in cards, any try to open /dev/dri or /sys is also stopped, and
fails a check.

A stand-in is not a real card. Also try noblue on your own screen
(README, Trying it once).

Run it from noblue's own folder, with fasmg and INCLUDE set as for
building. It takes a minute or two.

    python3 -I tests/noblue.py

Copyright (C) 2026 the noblue project. GPL version 3 only (LICENSE).
No warranty."""
import ctypes, os, shutil, signal, socket, struct, subprocess, sys, tempfile, termios, threading, time

HERE = os.path.dirname(os.path.abspath(__file__))
TOP = os.path.dirname(HERE)
RANDR = 140                                     # the number the stand-in X gives RandR
RANDR_NOTICE = 89                               # and the number of RandR's first notice
ROOT = 0x123                                    # the stand-in X's first root window
COOKIE = bytes(range(16))                       # the key the stand-in X lets in

fails = checks = 0
def need(ok, why):
    """One check. ok is whether it passed; why says what was checked,
    and is printed only if it failed."""
    global fails, checks
    checks += 1
    if not ok:
        fails += 1
        print('FAIL:', why)

if not os.environ.get('INCLUDE'):
    sys.exit('Set INCLUDE to the include folder of fasmg\'s x86 package first (README, For programmers).')
work = tempfile.mkdtemp()                       # a folder for this test's files, removed at the end
os.chdir(work)                                  # From here, its files are named from this folder: short
EXE = os.path.join(work, 'noblue')              # names, which fit noblue's rooms whatever the folder's name.
try:
    built = subprocess.run(['fasmg', os.path.join(TOP, 'noblue.asm'), EXE], capture_output=True, text=True)
except FileNotFoundError:
    sys.exit('fasmg was not found. Put it on your PATH first (README, For programmers).')
if built.returncode:
    sys.exit('fasmg could not build noblue.asm:\n' + built.stdout + built.stderr)
os.chmod(EXE, 0o755)

with open(EXE, 'rb') as f:                      # the program file's list of its parts: each one's kind and rights
    image = f.read()
at, size, count = struct.unpack_from('<Q', image, 32)[0], *struct.unpack_from('<HH', image, 54)
parts = [struct.unpack_from('<II', image, at + n * size) for n in range(count)]
need(all(rights & 3 != 3 for kind, rights in parts),
     'no part of the program both written and run: %r' % [(hex(k), r) for k, r in parts])
need([rights for kind, rights in parts if kind == 0x6474e551] == [6],
     'the stack marked read and written, never run: %r' % [(hex(k), r) for k, r in parts])

HOST = os.uname().nodename.encode()             # this computer's name, as noblue asks Linux
EMPTY = 'empty'                                 # a stand-in for Linux's folder of cards, with no cards
os.mkdir(EMPTY)

def settings(**more):
    """noblue's settings for one run. NOBLUE_DRI always names a
    stand-in folder, so no run can reach this computer's own cards.
    NOBLUE_SOCKET always names a stand-in too: the stand-in X's socket
    if the run gives one, else a name with no socket behind it. So no
    run can reach this computer's own X."""
    return {'NOBLUE_DRI': EMPTY, 'NOBLUE_SOCKET': 'no-X', **more}

def bare(*words, **more):
    """Run noblue once, with these words typed after "noblue", and
    these settings. Gives back how it ended: its answer in returncode,
    its words in stdout."""
    return subprocess.run([EXE, *words], env=settings(**more), capture_output=True, text=True, timeout=20)

def auth_file(entries):
    """Write a key file (Xauthority), and give back its name.
    Each entry is (display number, key), for this computer by its name;
    or (display number, key, family, address), to say who it is for."""
    path = 'Xauthority'
    field = lambda b: struct.pack('>H', len(b)) + b
    with open(path, 'wb') as f:
        for number, key, *where in entries:
            family, address = where or (256, HOST)
            f.write(struct.pack('>H', family) + field(address) + field(number)
                    + field(b'MIT-MAGIC-COOKIE-1') + field(key))
    return path

class Server:
    """A stand-in for X: as much of X as noblue talks to.
    It serves one run of noblue, on its own thread. What noblue sent it
    is kept, so the checks can look: the key, the tables, the requests.
    The settings below make it misbehave in one way or another."""
    def __init__(self, cookie=COOKIE, randr=True, sizes=(256, 0), notice=False, refuse_set=False,
                 vendor_said=None, crtcs_said=None, huge=False, hang_up=False,
                 refuse_first=False, late=False, rounds=None, screens=1, depths_said=2, pictures=2,
                 cut=None, lit=0, refuse_next=False, refuse_about=None, refuse_list=None,
                 refuse_select=False, notify=0, notice_kind=RANDR_NOTICE, then=None, stale=False,
                 query_extra=0, refuse_later=False, split=False):
        self.cookie = cookie                    # the key: the one it lets in
        self.randr = randr                      # RandR there or not
        self.sizes = self.now = sizes           # the tables: each screen driver's size, 0 for none;
        self.then = then                        # and from the second list of screen drivers on, if given
        self.notice = notice                    # X misbehaving: a notice before an answer;
        self.refuse_set = refuse_set            # a table refused;
        self.vendor_said = vendor_said          # a welcome whose maker's name's length lies;
        self.crtcs_said = crtcs_said            # a list of screen drivers whose count lies;
        self.huge = huge                        # the answer to this request (its two first bytes, as a
                                                # pair) with a length that wraps round when multiplied by 4;
        self.stale = stale                      # an answer to an earlier request, before each table's size;
        self.query_extra = query_extra          # so many fours added to the answer about RandR;
        self.refuse_later = refuse_later        # a refusal sent 0.3 seconds after the first second's tables;
        self.split = split                      # the welcome and each answer sent in two parts, a moment apart;
        self.hang_up = hang_up                  # X ending just before a table is sent
        self.refuse_first = refuse_first        # the first table refused, the later ones taken;
        self.late = late                        # the answer after that refusal 1.5 seconds late;
        self.refuse_next = refuse_next          # the request after that refusal refused too;
        self.refuse_about = refuse_about        # this RandR question about the first screen driver refused;
        self.refuse_list = refuse_list          # the list of screen drivers of this screen (0 the first) refused;
        self.refuse_select = refuse_select      # the change notices refused;
        self.notify = notify                    # so many notices sent at once, 0.3 seconds after the
        self.notice_kind = notice_kind          # first second's tables were set; and their kind
        self.rounds = rounds                    # X ending after so many lists of screen drivers
        self.screens = screens                  # X's screens: screen k's root window ROOT + k, its
        self.depths_said = depths_said          # screen drivers from 0x40 + 0x1000 * k; a depths' count that lies
        self.pictures = pictures                # how many kinds of picture each screen's first depth lists
        self.cut = cut                          # a welcome cut short: so many bytes after its first 8
        self.lit = lit                          # how many of each screen's screen drivers, from the first,
                                                # are showing a picture
        self.after = False                      # the next request is the one after the first refusal
        self.watched = []                       # each root window whose changes noblue asked to be told,
                                                # with the kinds of change asked for
        self.times = []                         # when each list of screen drivers was asked for
        self.syncs = 0                          # how many times it checked in with X (x_sync, GetInputFocus)
        self.key, self.set, self.asked = None, {}, []    # what noblue sent: its key, its tables, its requests
        self.sets = self.lists = 0              # how many tables, and lists of screen drivers, it asked
        self.path = 'X0'
        if os.path.exists(self.path):
            os.remove(self.path)
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.bind(self.path)
        self.sock.listen(1)
        self.sock.settimeout(10)
        self.thread = threading.Thread(target=self.serve, daemon=True)
        self.thread.start()

    def read(self, c, n):
        """Exactly n bytes from noblue; EOFError if it has gone."""
        data = b''
        while len(data) < n:
            more = c.recv(n - len(data))
            if not more:
                raise EOFError
            data += more
        return data

    def gaps(self):
        """The seconds between each list of screen drivers asked for and
        the next: how long each round took."""
        return [b - a for a, b in zip(self.times, self.times[1:])]

    def serve(self):
        """Take noblue's hello, check its key, send the welcome, then
        answer its requests one by one until it goes."""
        try:
            c, _ = self.sock.accept()
        except OSError:
            return
        def send(data):
            """Send noblue this; in two parts if split is set, the first
            of 5 bytes, so noblue must read on from where it stopped."""
            if self.split:
                c.sendall(data[:5])
                time.sleep(0.02)
                data = data[5:]
            c.sendall(data)
        try:
            head = self.read(c, 12)
            names, keys = struct.unpack('<HH', head[6:10])
            name = self.read(c, (names + 3) & ~3)[:names]
            self.key = self.read(c, (keys + 3) & ~3)[:keys]
            if name != b'MIT-MAGIC-COOKIE-1' or self.key != self.cookie:
                reason = b'No protocol specified'
                c.sendall(struct.pack('<BBHHH', 0, len(reason), 11, 0, (len(reason) + 3) // 4)
                          + reason.ljust((len(reason) + 3) & ~3, b'\0'))
                return
            vendor = b'fake'
            said = len(vendor) if self.vendor_said is None else self.vendor_said
            more = struct.pack('<IIIIHHBBBBBBBB4x', 1, 0x200000, 0x1fffff, 0, said, 65535, self.screens, 0,
                               0, 0, 32, 32, 8, 255) + vendor
            for k in range(self.screens):       # each screen, then its 2 depths: one of some kinds of picture, one of none
                more += (struct.pack('<IIIIIHHHHHHIBBBB', ROOT + k, 0x20, 0xffffff, 0, 0, 1024, 768, 270, 203,
                                     1, 1, 0x21, 0, 0, 24, self.depths_said)
                         + struct.pack('<BxH4x', 24, self.pictures) + b'\x21' * 24 * self.pictures
                         + struct.pack('<BxH4x', 1, 0))
            more = more[:self.cut]
            send(struct.pack('<BBHHH', 1, 0, 11, 0, len(more) // 4) + more)
            seq = 0
            while True:
                head = self.read(c, 4)
                op, minor, length = struct.unpack('<BBH', head)
                body = self.read(c, length * 4 - 4)
                seq += 1
                self.asked.append((op, minor))
                reply = lambda extra, data=b'': send(
                    struct.pack('<BBHI', 1, 0, seq, len(extra) // 4) + data.ljust(24, b'\0') + extra)
                after, self.after = self.after, False
                if after and self.late:
                    time.sleep(1.5)
                if (after and self.refuse_next
                        or op == RANDR and minor == self.refuse_about and body[:4] == struct.pack('<I', 0x40)
                        or op == RANDR and minor == 4 and self.refuse_select
                        or op == RANDR and minor == 25 and self.refuse_list is not None
                        and body[:4] == struct.pack('<I', ROOT + self.refuse_list)):
                    c.sendall(struct.pack('<BBHIHB', 0, 2, seq, 0, minor, op) + b'\0' * 21)
                elif (op, minor) == self.huge:    # 0x40000001 pieces: 4 bytes, once multiplied
                    c.sendall(struct.pack('<BBHI', 1, 0, seq, 0x40000001) + b'\1' + b'\0' * 23 + b'\0' * 4)
                elif op == 98:                  # QueryExtension
                    reply(b'\0' * 4 * self.query_extra,
                          struct.pack('<BBBB', 1 if self.randr else 0, RANDR, RANDR_NOTICE, 147))
                elif op == 43:                  # GetInputFocus
                    reply(b'')
                    self.syncs += 1
                    if self.syncs == 2 and self.notify:    # the second: the first second's tables are set
                        notices = struct.pack('<BBH', self.notice_kind, 0, seq) + b'\0' * 28
                        threading.Timer(0.3, c.sendall, (notices * self.notify,)).start()
                    if self.syncs == 2 and self.refuse_later:
                        refusal = struct.pack('<BBHIHB', 0, 2, seq, 0, 0, op) + b'\0' * 21
                        threading.Timer(0.3, c.sendall, (refusal,)).start()
                elif op == RANDR and minor == 0:
                    reply(b'', struct.pack('<II', 1, 5))
                elif op == RANDR and minor == 25 and self.lists == self.rounds:
                    return
                elif op == RANDR and minor == 25:
                    self.lists += 1
                    self.times.append(time.monotonic())
                    if self.then is not None and self.lists > 1:
                        self.now = self.then
                    if self.notice:             # a notice first, as X may send any time
                        c.sendall(struct.pack('<BBH', RANDR_NOTICE, 0, seq) + b'\0' * 28)
                    first = 0x40 + 0x1000 * (struct.unpack('<I', body[:4])[0] - ROOT)
                    crtcs = b''.join(struct.pack('<I', first + n) for n in range(len(self.now)))
                    count = len(self.now) if self.crtcs_said is None else self.crtcs_said
                    reply(crtcs, struct.pack('<IIHHHH', 0, 0, count, 0, 0, 0))
                elif op == RANDR and minor == 20:          # GetCrtcInfo: a mode, or 0 for none
                    crtc = struct.unpack('<I', body[:4])[0]
                    reply(b'', struct.pack('<I4HI', 0, 0, 0, 1024, 768, 0x7e if (crtc - 0x40) % 0x1000 < self.lit else 0))
                elif op == RANDR and minor == 22:
                    crtc = struct.unpack('<I', body[:4])[0]
                    if self.stale:              # an answer counted as an earlier request's, saying 16
                        c.sendall(struct.pack('<BBHI', 1, 0, seq - 1, 0) + struct.pack('<H', 16).ljust(24, b'\0'))
                    reply(b'', struct.pack('<H', self.now[(crtc - 0x40) % 0x1000]))
                    if self.hang_up:
                        return
                elif op == RANDR and minor == 24:
                    crtc, size = struct.unpack('<IH', body[:6])
                    tables = struct.unpack('<%dH' % (3 * size), body[8:8 + 6 * size])
                    self.set[crtc] = tables[:size], tables[size:2 * size], tables[2 * size:]
                    self.sets += 1
                    if self.refuse_set or self.refuse_first and self.sets == 1:
                        c.sendall(struct.pack('<BBHIHB', 0, 2, seq, size, minor, op) + b'\0' * 21)
                        self.after = self.sets == 1
                elif op == RANDR and minor == 4:
                    self.watched.append(struct.unpack('<II', body[:8]))
                else:
                    c.sendall(struct.pack('<BBH', 0, 1, seq) + b'\0' * 28)    # BadRequest
        except (EOFError, OSError):
            pass
        finally:
            c.close()

GETRESOURCES, GETCRTC, GETGAMMA = 0xC04064A0, 0xC06864A1, 0xC02064A4     # what noblue asks of a card
GETPROPERTY, GETPROPBLOB, GETPROPERTIES = 0xC04064AA, 0xC01064AC, 0xC02064B9
DROP_MASTER = 0x641F                                                    # give back the master role
SETTINGS = b'DEGAMMA_LUT', b'GAMMA_LUT_SIZE', b'CTM', b'GAMMA_LUT'      # a screen driver's, as Linux names them

def lut(size, blue=0, at=None):
    """A newer color table (GAMMA_LUT), as Linux hands it over: size
    entries, each of red, green, blue and 2 bytes not used. Red and
    green climb evenly. Blue is the given value in every entry; or, if
    at is given, in that one entry only, and 0 in the rest."""
    return b''.join(struct.pack('<4H', n * 65535 // (size - 1), n * 65535 // (size - 1),
                                blue if at in (None, n) else 0, 0) for n in range(size))

def driver(new=None, old=(), on=True, extra=0):
    """One screen driver of a stand-in card.
    new:   its newer tables, as a list. Each time noblue asks, it gets
           the next one, and the last one from then on. An empty list
           means none is set. None means no GAMMA_LUT among its
           settings, as on old cards.
    old:   the blue list of its older table.
    on:    whether it is showing a screen.
    extra: how many more settings it has, after GAMMA_LUT."""
    return dict(new=new, old=old, on=on, extra=extra)

class Card:
    """A stand-in graphics card. It gives the answers Linux would give
    to each question noblue asks a card. Its screen driver n has the
    number 50 + n, and that one's newer table the number 850 + n.
    refuse: the questions it will not answer, with this error's number:
    22 says "not valid", 95 "not supported"."""
    def __init__(self, *drivers, refuse=(), error=22):
        self.drivers, self.refuse, self.error = drivers, refuse, error

    def driver(self, number):
        return self.drivers[number - 50] if 50 <= number < 50 + len(self.drivers) else None

    def answer(self, request, block, mem):
        """Answer one question. request is the question's number, block
        is where noblue's form is, and mem is noblue's memory. The form
        is filled in there, as Linux would. Gives back 0 for done, or
        minus an error's number."""
        get = lambda form, at: struct.unpack(form, mem.read(block + at, struct.calcsize(form)))
        put = lambda form, at, *values: mem.write(block + at, struct.pack(form, *values))
        if request in self.refuse:
            return -self.error
        if request == DROP_MASTER:              # as if noblue had been made master, and gave it back
            return 0
        if request == GETRESOURCES:
            where, room = get('<Q', 8)[0], get('<I', 36)[0]
            if room >= len(self.drivers):
                mem.write(where, struct.pack('<%dI' % len(self.drivers), *range(50, 50 + len(self.drivers))))
            put('<4I', 32, 0, len(self.drivers), 0, 0)
        elif request == GETCRTC:
            d = self.driver(get('<I', 12)[0])
            if not d:
                return -2
            put('<II', 28, len(d['old']), d['on'])
        elif request == GETGAMMA:
            number, size, red, green, blue = get('<IIQQQ', 0)
            d = self.driver(number)
            if not d or size != len(d['old']):
                return -22
            straight = struct.pack('<%dH' % size, *(n * 65535 // (size - 1) for n in range(size)))
            mem.write(red, straight)
            mem.write(green, straight)
            mem.write(blue, struct.pack('<%dH' % size, *d['old']))
        elif request == GETPROPERTIES:
            where, values, room, number = get('<QQII', 0)
            d = self.driver(number)
            if not d:
                return -22
            ids = [1, 2, 3] + [4] * (d['new'] is not None) + list(range(5, 5 + d['extra']))   # an old card
            values_of = {2: 4096, 4: number + 800 if d['new'] else 0}                     # has no GAMMA_LUT
            shown = ids[:room]                  # as Linux does: as many as there is room for, and the count
            mem.write(where, struct.pack('<%dI' % len(shown), *shown))
            mem.write(values, struct.pack('<%dQ' % len(shown), *(values_of.get(n, 0) for n in shown)))
            put('<I', 16, len(ids))
        elif request == GETPROPERTY:
            number = get('<I', 16)[0]
            if not number:
                return -2
            put('32s', 24, SETTINGS[number - 1] if number <= 4 else b'OTHER')
        elif request == GETPROPBLOB:
            number, length, where = get('<IIQ', 0)
            d = self.driver(number - 800)
            if not d or not d['new']:
                return -2
            table = d['new'].pop(0) if len(d['new']) > 1 else d['new'][0]
            if length == len(table):
                mem.write(where, table)
            put('<I', 4, len(table))
        else:
            return -25
        return 0

class Memory:
    """The memory of noblue while it runs. Linux offers it as a file,
    which the stand-in card reads noblue's forms from and writes its
    answers to."""
    def __init__(self, pid):
        self.fd = os.open('/proc/%d/mem' % pid, os.O_RDWR)
    def read(self, at, count):
        return os.pread(self.fd, count, at)
    def write(self, at, data):
        os.pwrite(self.fd, data, at)

LIBC = ctypes.CDLL(None, use_errno=True)
LIBC.ptrace.argtypes = ctypes.c_long, ctypes.c_long, ctypes.c_void_p, ctypes.c_void_p
LIBC.ptrace.restype = ctypes.c_long
TRACEME, GETREGS, SETREGS, SYSCALL, SETOPTIONS = 0, 12, 13, 24, 0x4200   # ptrace's requests
class Registers(ctypes.Structure):              # Linux's user_regs_struct, x86-64
    _fields_ = [(name, ctypes.c_ulong) for name in
                ('r15 r14 r13 r12 rbp rbx r11 r10 r9 r8 rax rcx rdx rsi rdi orig_rax rip cs eflags rsp ss '
                 'fs_base gs_base ds es fs gs').split()]

OPENINGS = []                                 # how each stand-in card was opened, in every run
FIRSTS = []                                     # and what was asked of it first
OPENED = []                                     # the names of the cards opened, in the last run
SOCKETS = []                                    # the numbers Linux gave noblue's sockets, in the last run
REAL = []                                       # this computer's own cards, or Linux's files about them, that
                                                # noblue tried to open, in every run: never let through
POWER = b'/device/power/runtime_status'         # how the name of the file that says if a card sleeps ends

def traced(words, env, cards, spoil=None, power={}, no_null=False, closed=(), fail_open={}, fail_write=None):
    """Run noblue with stand-in cards, and give back its answer and its
    words.
    cards holds each stand-in card by its file's name. Linux stops
    noblue at each call it makes (ptrace). A call to a card is answered
    here, and Linux's own call is skipped. Every other call goes on to
    Linux as usual.
    spoil: which reading of the folder's list of names is made to fail
    (1 for the first, 2 for the second), as if Linux could not read it.
    power: what Linux says of each card's sleep, by its name, like
    "suspended". noblue asks for it inside the stand-in folder; that is
    sent to a file of the test's. A card not named has no such file.
    no_null: /dev/null cannot be opened.
    closed: file numbers closed before noblue starts, like 0.
    fail_open: cards that cannot be opened, by name, each with the
    error's number Linux gives: 2 says "no such file" (the card has
    just gone), 13 "not allowed".
    fail_write: which of noblue's writes to its output fails (1 for the
    first), as if Linux could not write it.
    If Linux does not allow ptrace here (some containers forbid it), the
    answer is None, with words that say so: that fails the check."""
    OPENED.clear()
    SOCKETS.clear()
    folder = env['NOBLUE_DRI'].encode() + b'/'
    lists = writes = 0
    out, w = os.pipe()
    pid = os.fork()
    if pid == 0:                                # the new process: it becomes noblue
        try:
            os.dup2(w, 1)
            for number in closed:
                os.close(number)
            if LIBC.ptrace(TRACEME, 0, None, None):
                os._exit(126)                   # ptrace is not allowed here
            os.kill(os.getpid(), signal.SIGSTOP)
            os.execve(EXE, [EXE, *words], env)
        finally:
            os._exit(127)
    os.close(w)
    if not os.WIFSTOPPED(os.waitpid(pid, 0)[1]):
        os.close(out)
        return None, 'Linux does not allow ptrace here, so the stand-in cards cannot be tried'
    timer = threading.Timer(20, os.kill, (pid, signal.SIGKILL))    # no run may last over 20 seconds
    timer.start()
    LIBC.ptrace(SETOPTIONS, pid, None, 1 | 0x100000)     # its calls told from signals; ended if this test ends
    mem, opened, regs, entering, answer, sig = None, {}, Registers(), True, None, 0
    fresh = set()                               # cards opened and not yet asked anything
    def skip(given):
        """Skip Linux's own call, the one noblue is stopped at; noblue
        gets this answer in its place."""
        nonlocal answer
        answer = given
        regs.orig_rax = 2 ** 64 - 1             # no such call: Linux does nothing
        LIBC.ptrace(SETREGS, pid, None, ctypes.byref(regs))
    while True:
        LIBC.ptrace(SYSCALL, pid, None, sig)
        status = os.waitpid(pid, 0)[1]
        if not os.WIFSTOPPED(status):
            break
        sig = os.WSTOPSIG(status)
        if sig != signal.SIGTRAP | 0x80:        # a signal, passed on; but not the stop after it starts
            sig = 0 if sig == signal.SIGTRAP else sig
            continue
        sig = 0
        LIBC.ptrace(GETREGS, pid, None, ctypes.byref(regs))
        if entering:
            call, name_at, how = regs.orig_rax, regs.rdi, regs.rsi
            lists += call == 217
            if call == 2:                               # a file to open: one that says if a card sleeps?
                mem = mem or Memory(pid)
                path = mem.read(name_at, 250).split(b'\0')[0]
                if path.startswith(folder) and path.endswith(POWER):    # yes: sent to a file of the test's
                    state = power.get(path[len(folder):].split(b'/')[0].decode('latin1'))
                    to = 'power-' + state if state else '/nonexistent'    # a short name, so it fits
                    if state:                                             # where the long one was
                        with open(to, 'w') as f:
                            f.write(state + '\n')
                    assert len(to) < len(path)
                    mem.write(name_at, to.encode() + b'\0')
                failing = fail_open.get(os.path.basename(path).decode('latin1'))     # a card that fails?
                if path == b'/dev/null' and no_null:
                    failing = 13
                if path.startswith((b'/dev/dri', b'/sys')):     # this computer's own: never let through
                    REAL.append(path)
                    failing = 13
                if failing:                             # it cannot be opened
                    skip(-failing)
            if call == 1 and regs.rdi == 1:             # a write to its output: the one to fail?
                writes += 1
                if writes == fail_write:
                    skip(-5)
            if call == 217 and lists == spoil:          # this reading of the names: an error
                skip(-5)
            if call == 16 and regs.rdi in opened:       # a request to a card: the stand-in answers
                if regs.rdi in fresh:                   # the first since the card was opened
                    FIRSTS.append(regs.rsi)
                    fresh.discard(regs.rdi)
                skip(opened[regs.rdi].answer(regs.rsi, regs.rdx, mem))
        elif call == 2 and regs.rax < 2 ** 63 and answer is None:     # a file opened: a card's?
            mem = mem or Memory(pid)
            name = os.path.basename(mem.read(name_at, 250).split(b'\0')[0].decode('latin1'))
            opened[regs.rax] = cards.get(name)
            if not opened[regs.rax]:
                del opened[regs.rax]
            else:
                OPENINGS.append(how & 3)        # how the card was opened: 0 is for reading only
                OPENED.append(name)
                fresh.add(regs.rax)
        elif call == 41:                                # a socket made
            SOCKETS.append(regs.rax)
        elif answer is not None:
            regs.rax = answer % 2 ** 64
            LIBC.ptrace(SETREGS, pid, None, ctypes.byref(regs))
            answer = None
        entering = not entering
    timer.cancel()
    with os.fdopen(out, 'rb') as f:
        said = f.read().decode('latin1').strip()
    if mem:
        os.close(mem.fd)
    return (os.WEXITSTATUS(status) if os.WIFEXITED(status) else -os.WTERMSIG(status)), said

CARDS = [EMPTY]                                 # the folder of cards of the last run

def run(server, entries=((b'0', COOKIE),), *words, cards=EMPTY, home=None, stand_ins=None, **more):
    """Run noblue against the stand-in X, and give back its answer and
    its words.
    entries:   what goes in its key file. Or, with home given, no key
               file is named, and noblue looks for home's .Xauthority.
    words:     what is typed after "noblue": nothing, watch, or off.
    cards:     the folder of cards it is pointed at.
    stand_ins: stand-in cards, each by its file's name, in a new folder.
    more:      spoil, power, no_null, closed, fail_open and fail_write,
               as in traced."""
    if stand_ins:
        cards = os.path.basename(tempfile.mkdtemp(dir=work))
        for name in stand_ins:
            open(os.path.join(cards, name), 'w').close()
    CARDS[0] = cards
    env = dict(DISPLAY=':0', NOBLUE_SOCKET=server.path, NOBLUE_DRI=cards)
    if home:
        env['HOME'] = home
    else:
        env['XAUTHORITY'] = auth_file(entries)
    try:
        if stand_ins:
            answer = traced(words, env, stand_ins, **more)
        else:
            p = bare(*words, **env)
            answer = p.returncode, p.stdout.strip()
    except subprocess.TimeoutExpired:
        answer = None, 'no end within 20 seconds'
    server.thread.join(5)
    server.sock.close()
    return answer

def right(tables, size):
    """Is this a table as noblue should set it? Red and green must
    climb evenly from 0 to 65535 over its size, and blue must be 0 in
    every entry."""
    straight = [n * 65535 // (size - 1) for n in range(size)]
    red, green, blue = tables
    return len(blue) == size and list(red) == straight and list(green) == straight and set(blue) == {0}

NONE_SEEN = 'noblue: 0 screens, 0 with no color table, blue at most 0'     # what it says with no cards
ENDED = 'noblue: X cannot be reached, or has ended'

s = Server()
code, said = run(s)
need(s.key == COOKIE, 'the key from the Xauthority file sent: %r' % s.key)
need(list(s.set) == [0x40], 'a table set for the screen driver with one, none for the one without: %r'
     % list(s.set))
if 0x40 in s.set:
    red, green, blue = s.set[0x40]
    straight = [n * 65535 // 255 for n in range(256)]
    need(list(red) == straight and list(green) == straight, 'red and green straight, 0 to 65535')
    need(set(blue) == {0}, 'blue 0 in all 256: %r' % sorted(set(blue))[:5])
need(code == 1 and said == 'noblue: 0 screens, 0 with no color table, blue at most 0',
     'X did all, but no card for Linux to check: answer 1, said so: %r' % ((code, said),))
need(s.asked[-1:] == [(43, 0)], 'an answer asked after the tables, so all was done: %r' % s.asked[-3:])

s = Server()
code, said = run(s, ((b'1', b'x' * 16), (b'0', COOKIE), (b'', b'y' * 16)))
need(s.key == COOKIE, 'several keys: the one for display 0 picked: %r' % s.key)

s = Server()
code, said = run(s, ((b'0', b'o' * 16, 256, b'othercomputer'), (b'0', COOKIE)))
need(s.key == COOKIE, 'another computer\'s key for display 0 first: passed by, this one\'s taken: %r' % s.key)

s = Server()
code, said = run(s, ((b'0', b'o' * 16, 256, HOST + b'x'), (b'0', COOKIE)))
need(s.key == COOKIE, 'a name only starting as this computer\'s: passed by: %r' % s.key)

s = Server()                                    # Linux keeps its release's name just after the computer's
code, said = run(s, ((b'0', COOKIE, 256, HOST.ljust(65, b'\0') + os.uname().release.encode()),))
need(s.key == b'' and code == 1,
     'a name longer than a computer\'s can be, made to match the memory after this one\'s: passed by, '
     'no key sent: %r' % ((s.key, code),))

for name, why in ((HOST + b'\0\0', 'with two 0 bytes after it'), (HOST[:-1], 'cut by one letter'),
                  (b'', 'with no letters at all')):
    s = Server()
    code, said = run(s, ((b'0', COOKIE, 256, name),))
    need(s.key == b'' and code == 1,
         'this computer\'s name %s: not exactly its name, passed by, no key sent: %r' % (why, (s.key, code)))

others = tuple((b'%d' % n, b'o' * 16) for n in range(1, 2001))
s = Server()
code, said = run(s, others + ((b'0', COOKIE),))
need(s.key == COOKIE and os.path.getsize(os.path.join(work, 'Xauthority')) > 100000,
     'a key file of over 100,000 bytes, this display\'s key last: found: %r' % ((s.key, code, said),))

long_key = bytes(range(256)) * 255 + b'end'
s = Server()
code, said = run(s, ((b'0', long_key),))
need(s.key == long_key and code == 1 and 'refused' in said,
     'a key of 65,283 bytes, nearly the longest a key file can hold: sent whole, X refuses it, '
     'answer 1: %r' % ((len(s.key or b''), code, said),))

s = Server()
code, said = run(s, ((b'0', COOKIE, 65535, b''),))
need(s.key == COOKIE, 'a key for any computer: taken: %r' % s.key)

s = Server()
code, said = run(s, ((b'1', b'x' * 16), (b'', COOKIE)))
need(s.key == COOKIE, 'a key for display 1, then one for any display: the second taken: %r' % s.key)

s = Server()
code, said = run(s, ((b'0', COOKIE, 0, b'\x7f\0\0\1'),))
need(s.key == b'' and code == 1, 'a key for the network only: passed by, none sent: %r' % ((s.key, code),))

s = Server()
code, said = run(s, ((b'0', b'z' * 16),))
need(code == 1 and 'refused' in said, 'a wrong key: refused, answer 1: %r' % ((code, said),))

s = Server(randr=False)
code, said = run(s)
need(code == 1 and 'RandR' in said and not s.set, 'no RandR: answer 1, nothing set: %r' % ((code, said),))

s = Server(notice=True)
code, said = run(s)
need(0x40 in s.set and code == 1 and said.startswith('noblue: 0 screens'),
     'a notice before an answer: passed by, the tables still set: %r' % ((code, said),))

s = Server(refuse_set=True)
code, said = run(s)
need(code == 1 and 'refused' in said, 'a table refused by X: answer 1, said so: %r' % ((code, said),))

s = Server(sizes=(4096,))
code, said = run(s)
need(0x40 in s.set and right(s.set[0x40], 4096),
     'a table of 4096, as newer cards have: red and green straight, blue 0 in all')

s = Server(sizes=(255, 256))
code, said = run(s)
need(sorted(s.set) == [0x40, 0x41] and right(s.set[0x40], 255) and right(s.set[0x41], 256),
     'an odd size (255), padded right, and the next table: each whole and right: %r' % sorted(s.set))

s = Server()
code, said = run(s, ((b'0', COOKIE),), 'off')
straight = [n * 65535 // 255 for n in range(256)]
need(0x40 in s.set and all(list(t) == straight for t in s.set[0x40]) and code == 0
     and said == 'noblue: off: blue is back. Every color table is plain again. Not checked.',
     'noblue off: red, green and blue straight again, answer 0, said so: %r' % ((code, said),))

s = Server(refuse_set=True)
code, said = run(s, ((b'0', COOKIE),), 'off')
need(code == 1 and said == 'noblue: X refused (its key, or a request)',
     'noblue off, the table refused by X: refused said, answer 1, not "blue is back": %r' % ((code, said),))

UNSET = 'noblue: some color tables were not set: too big for noblue, or too many'
s = Server(sizes=(8192, 256))
code, said = run(s, ((b'0', COOKIE),), 'off')
need(code == 1 and said == UNSET and list(s.set) == [0x41] and all(list(t) == straight for t in s.set[0x41]),
     'noblue off, a table bigger than it holds beside one of 256: the 256 made plain, the big one said '
     'to be not set, answer 1: %r' % ((code, said, sorted(s.set)),))

p = bare(DISPLAY='otherpc:0')
need(p.returncode == 1 and 'no display' in p.stdout,
     'another computer\'s display: refused, answer 1: %r' % ((p.returncode, p.stdout.strip()),))

for display in (':123456789', ':0x', ':0.x', ':', ''):
    p = bare(DISPLAY=display)
    need(p.returncode == 1 and 'no display' in p.stdout,
         'the display %r, not a number of 8 figures at most, alone or with a screen\'s: refused, '
         'not guessed at: %r' % (display, (p.returncode, p.stdout.strip())))

for display in (':0.0', ':0.12', ':00000000'):
    s = Server()
    p = bare(DISPLAY=display, NOBLUE_SOCKET=s.path,
             XAUTHORITY=auth_file(((display[1:].split('.')[0].encode(), COOKIE),)))
    s.thread.join(5)
    s.sock.close()
    need(s.key == COOKIE and 0x40 in s.set,
         'the display %r: taken, its key found, the tables set: %r' % (display, p.stdout.strip()))

for words in (['bogus'], ['off', 'extra'], ['watch', 'extra']):
    p = bare(*words, DISPLAY='otherpc:0')
    need(p.returncode == 1 and 'use it as' in p.stdout,
         'the words %r: how to use it said, answer 1, nothing tried: %r' % (words, (p.returncode, p.stdout.strip())))

p = bare('version', DISPLAY='otherpc:0')
need(p.returncode == 0 and p.stdout == 'noblue: version 1.2\n',
     'noblue version: its version said, answer 0, X not needed: %r' % ((p.returncode, p.stdout),))

for cut in (0, 20, 28):
    s = Server(cut=cut)
    code, said = run(s)
    need(code == 1 and 'add up' in said and not s.set,
         'a welcome cut to %d bytes after its first 8, too short for its fixed facts: refused, '
         'answer 1: %r' % (cut, (code, said)))

for cut, where in ((60, 'its screen'), (100, 'its screen\'s first depth')):
    s = Server(cut=cut)
    code, said = run(s)
    need(code == 1 and 'add up' in said and not s.set,
         'a welcome cut to %d bytes after its first 8, in the middle of %s: refused, nothing past its end '
         'read, answer 1: %r' % (cut, where, (code, said)))

s = Server(split=True, sizes=(255, 256))
code, said = run(s)
need(code == 1 and said == NONE_SEEN and sorted(s.set) == [0x40, 0x41] and right(s.set[0x40], 255)
     and right(s.set[0x41], 256),
     'X\'s welcome and each answer coming in two parts, a moment apart: each read whole, the tables set '
     'right: %r' % ((code, said, sorted(s.set)),))

s = Server(vendor_said=60000)
code, said = run(s)
need(code == 1 and 'add up' in said and not s.set,
     'a welcome whose counts lie (a maker\'s name past its end): refused, answer 1: %r' % ((code, said),))

s = Server(crtcs_said=9)
code, said = run(s)
need(code == 1 and 'add up' in said and not s.set,
     'a list of screen drivers claiming 9, holding 2: refused, answer 1: %r' % ((code, said),))

p = bare(DISPLAY=':0', NOBLUE_SOCKET='/' + 'x' * 200)
need(p.returncode == 1 and 'too long' in p.stdout,
     'a socket name longer than its room: refused, answer 1: %r' % ((p.returncode, p.stdout.strip()),))

s = Server()
code, said = run(s, home='/' + 'h' * 5000)
need(code == 1 and 'refused' in said and s.key == b'',
     'a home folder name longer than its room: no key sent, X refuses, answer 1: %r' % ((code, said),))

s = Server(sizes=(256,) * 200)
code, said = run(s)
need(len(s.set) == 200 and all(right(t, 256) for t in s.set.values()),
     'a video wall: 200 screen drivers, each set right: %d set' % len(s.set))

s = Server(sizes=(256,) * 257, screens=2)
code, said = run(s)
need(code == 1 and said.split('\n') == [UNSET, 'noblue: 0 screens, 0 with no color table, blue at most 0']
     and sorted(s.set) == [k * 0x1000 + 0x40 + n for k in (0, 1) for n in range(256)]
     and all(right(t, 256) for t in s.set.values()),
     'two X screens of 257 screen drivers each, more than it holds: the first 256 of each set right, the '
     'rest said to be not set, answer 1: %r' % ((code, said, len(s.set)),))

UNSOUND = 'noblue: X\'s answer does not add up'
s = Server(huge=(98, 0))
code, said = run(s)
need(code == 1 and said == UNSOUND and not s.set,
     'an answer\'s length that would wrap round: refused, said so, answer 1: %r' % ((code, said),))

s = Server(huge=(RANDR, 25), screens=2)
code, said = run(s)
need(code == 1 and said == UNSOUND and s.asked.count((RANDR, 25)) == 1,
     'the first X screen\'s list of screen drivers not adding up: the end, nothing more asked of X, not even '
     'the second screen\'s list: %r' % ((code, said, s.asked.count((RANDR, 25))),))

for extra, fits in ((65530, True), (65531, False)):
    s = Server(query_extra=extra)
    code, said = run(s)
    need(code == 1 and (0x40 in s.set if fits else said == UNSOUND and not s.set),
         'an answer %d bytes long, %s noblue\'s room for one (262,152 bytes): %s: %r'
         % (32 + 4 * extra, 'just filling' if fits else '4 bytes over',
            'read, the tables set' if fits else 'refused as not adding up, nothing set', (code, said, len(s.set))))

s = Server(stale=True)
code, said = run(s)
need(code == 1 and list(s.set) == [0x40] and right(s.set[0x40], 256),
     'an answer counted as an earlier request\'s, saying a table of 16, before each real one: passed by, the '
     'table set with the real size, 256: %r' % ((code, said, [len(t[2]) for t in s.set.values()]),))

s = Server(sizes=(1, 256))
code, said = run(s)
need(code == 1 and said == NONE_SEEN and list(s.set) == [0x41],
     'X saying a table of 1 entry, too few to climb from 0 to 65535: not set, no crash, the next one set: %r'
     % ((code, said, sorted(s.set)),))

gone, w = os.pipe()                              # its reader gone before it prints
os.close(gone)
p = subprocess.run([EXE], env=settings(DISPLAY='otherpc:0'), stdout=w, stderr=subprocess.DEVNULL, timeout=20)
os.close(w)
need(p.returncode == 1, 'its words\' reader gone: still answer 1, not ended by a signal: %r' % p.returncode)

s = Server(hang_up=True)
code, said = run(s)
need(code == 1 and said == ENDED,
     'X gone just before a table is sent: answer 1, said so alone (no check after), not ended by a signal: %r'
     % ((code, said),))

cards = 'dri'                                    # a stand-in for /dev/dri: folders open, but answer no card questions
for name in ('card0', 'card12', 'renderD128', 'cardx'):
    os.makedirs(os.path.join(cards, name))
s = Server()
code, said = run(s, cards=cards)
lines = said.split('\n')
named = sorted(l.split('/')[-1].split()[0] for l in lines if 'cannot be opened' in l)
need(code == 1 and named == ['card0', 'card12'] and lines[-1].startswith('noblue: 2 screens, 2 with no color table'),
     'cards past card9 looked at; one that cannot be opened named and counted, not passed by; '
     'renderD128 and cardx left out: %r' % ((code, said),))

unlisted = 'dri2'                                # a card that opens but will not list its screens: a plain file
os.makedirs(unlisted)
open(os.path.join(unlisted, 'card3'), 'w').close()
s = Server()
code, said = run(s, cards=unlisted)
lines = said.split('\n')
need(code == 1 and len(lines) == 2 and 'card3 cannot be opened, or will not list' in lines[0]
     and lines[1].startswith('noblue: 1 screen, 1 with no color table'),
     'a card that will not list its screens: named and counted, not passed by: %r' % ((code, said),))

long_name = 'dri3'                               # a card whose name is too long for noblue's room
os.makedirs(long_name)
open(os.path.join(long_name, 'card0' + 'x' * 120), 'w').close()
s = Server()
code, said = run(s, cards=long_name)
need(code == 1 and said == 'noblue: 1 screen, 1 with no color table, blue at most 0',
     'a card whose name is too long to look at (125 letters): counted as a screen with no table, answer 1: %r'
     % ((code, said),))

for sizes in ((4097,), (8192, 256), (256, 8192)):
    s = Server(sizes=sizes)
    code, said = run(s)
    need(code == 1 and sorted(s.set) == [0x40 + n for n, size in enumerate(sizes) if size == 256]
         and all(right(t, 256) for t in s.set.values()) and said.split('\n') == [UNSET, NONE_SEEN],
         'tables of %r entries: the one bigger than it holds not set, and said so, the others still set '
         'right, answer 1: %r' % (sizes, (code, said, sorted(s.set))))

REFUSED = 'noblue: X refused (its key, or a request)'
s = Server(sizes=(256, 256, 256), refuse_first=True)
code, said = run(s)
need(code == 1 and sorted(s.set) == [0x40, 0x41, 0x42] and all(right(t, 256) for t in s.set.values())
     and said.split('\n') == [REFUSED, NONE_SEEN],
     'three tables, the first refused by X: the other two still set, refused said, then Linux\'s check, '
     'answer 1: %r' % ((code, said, sorted(s.set)),))

for minor, question in ((20, 'what it shows'), (22, 'its table\'s size')):
    s = Server(sizes=(256, 256, 256), refuse_about=minor)
    code, said = run(s)
    need(code == 1 and sorted(s.set) == [0x41, 0x42] and all(right(t, 256) for t in s.set.values())
         and said.split('\n') == [REFUSED, NONE_SEEN],
         'three screen drivers, X refusing to say %s for the first (as when just unplugged): the other two '
         'still set, refused said, then Linux\'s check, answer 1: %r' % (question, (code, said, sorted(s.set))))

s = Server(screens=2, refuse_list=0)
code, said = run(s)
need(code == 1 and sorted(s.set) == [0x1040] and right(s.set[0x1040], 256) and said.split('\n') == [REFUSED, NONE_SEEN],
     'two X screens, X refusing to list the first one\'s screen drivers: the second one\'s still set, refused '
     'said, then Linux\'s check, answer 1: %r' % ((code, said, sorted(s.set)),))

WATCHED = [REFUSED, NONE_SEEN, NONE_SEEN, ENDED]
s = Server(refuse_first=True, rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == WATCHED and s.sets == 3 and 0x40 in s.set and right(s.set[0x40], 256),
     'the watch, a table refused once: said once with what Linux found, set again each second (3 times), '
     'what it found said again once the refusal is over, the end when X ends: %r' % ((code, said, s.sets),))

s = Server(refuse_first=True, late=True, rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == WATCHED and s.sets == 3,
     'the watch, an answer come late after a refusal: not taken for the next request\'s, the tables '
     'still set each second: %r' % ((code, said, s.sets),))

s = Server(sizes=(256, 256), refuse_first=True, refuse_next=True, rounds=2)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == WATCHED and s.sets == 3,
     'the watch, a table refused and then the next question too: the next second starts clean, so its '
     'tables are set and its check is said: %r' % ((code, said, s.sets),))

s = Server(refuse_set=True, rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == [REFUSED, NONE_SEEN, ENDED] and s.sets == 3,
     'the watch, a table refused every second: Linux\'s check still runs, and both lines are said, once: %r'
     % ((code, said, s.sets),))

s = Server(sizes=(256,), refuse_first=True, refuse_next=True, rounds=2)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == WATCHED and s.sets == 2,
     'the watch, a table refused and then the check-in with X after it: that refusal is left over, but '
     'the next second starts clean, so its check is said alone: %r' % ((code, said, s.sets),))

NO_NOTICES = 'noblue: X refused to tell noblue of screen changes: the tables are set each second only'
s = Server(refuse_select=True, rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == [NO_NOTICES, NONE_SEEN, ENDED] and s.sets == 3,
     'the watch, X refusing to send change notices: said once, and the tables still set each second, '
     '3 times: %r' % ((code, said, s.sets),))

s = Server(rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
gaps = s.gaps()
need(code == 1 and len(gaps) == 2 and all(0.95 < gap < 1.25 for gap in gaps),
     'the watch: a new round each second, no sooner and not much later: %r' % ((code, gaps),))

s = Server(rounds=3, notify=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
gaps = s.gaps()
need(code == 1 and len(gaps) == 2 and 0.25 < gaps[0] < 0.6 and 0.95 < gaps[1] < 1.25,
     'the watch, 3 notices at once, 0.3 seconds after a round: a new round at once, the other two notices '
     'read without waiting, so the round after is a second later: %r' % ((code, gaps),))

s = Server(rounds=3, notify=1, notice_kind=RANDR_NOTICE + 1)
code, said = run(s, ((b'0', COOKIE),), 'watch')
gaps = s.gaps()
need(code == 1 and len(gaps) == 2 and 0.25 < gaps[0] < 0.6 and 0.95 < gaps[1] < 1.25,
     'the watch, RandR\'s second kind of notice (a screen driver or an output changed), 0.3 seconds after a '
     'round: a new round at once too: %r' % ((code, gaps),))

s = Server(rounds=3, notify=3, notice_kind=34)
code, said = run(s, ((b'0', COOKIE),), 'watch')
gaps = s.gaps()
need(code == 1 and said.split('\n') == [NONE_SEEN, ENDED] and len(gaps) == 2
     and all(0.95 < gap < 1.25 for gap in gaps),
     'the watch, 3 notices that the keyboard\'s layout changed, 0.3 seconds after a round: passed by, no new '
     'round for them, and the wait not started over, so rounds still come each second: %r' % ((code, said, gaps),))

s = Server(rounds=3, refuse_later=True)
code, said = run(s, ((b'0', COOKIE),), 'watch')
gaps = s.gaps()
need(code == 1 and said.split('\n') == [NONE_SEEN, REFUSED, NONE_SEEN, ENDED] and len(gaps) == 2
     and 0.25 < gaps[0] < 0.6,
     'the watch, a refusal coming while it waits: said, then a round at once, with its line said again '
     'after it: %r' % ((code, said, gaps),))

s = Server(sizes=(8192, 256), then=(256, 256), rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said.split('\n') == [UNSET, NONE_SEEN, NONE_SEEN, ENDED],
     'the watch, a table too big in the first round only: "not set" said then, and not in the next round, '
     'so the line is said again alone: %r' % ((code, said),))

s = Server(huge=(43, 0), rounds=3)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(code == 1 and said == UNSOUND and s.lists == 0,
     'the watch, X\'s answer not adding up just after the change notices are asked: the end, said so, no '
     'table asked about after it: %r' % ((code, said, s.lists),))

def started(server, how, *words, key_file=None, out=subprocess.DEVNULL):
    """Run noblue against the stand-in X in an odd way, and give back
    its answer: None if it did not end within 20 seconds.
    how:      a line for the shell that starts it, "$0" standing for
              noblue; or None, to start it plainly.
    key_file: its key file, if not one with the right key.
    out:      where its words go."""
    env = settings(DISPLAY=':0', NOBLUE_SOCKET=server.path, XAUTHORITY=key_file or auth_file(((b'0', COOKIE),)))
    try:
        code = subprocess.run((['/bin/sh', '-c', how] if how else []) + [EXE, *words], env=env, stdout=out,
                              timeout=20).returncode
    except subprocess.TimeoutExpired:
        code = None
    server.thread.join(5)
    server.sock.close()
    return code

s = Server(rounds=3)
code = started(s, 'exec "$0" "$@" >&-', 'watch')
need(code == 1 and s.sets == 3,
     'the watch started with its words\' output closed (>&-): its words kept out of X\'s socket, the '
     'tables set each second: %r' % ((code, s.sets),))

fifo = os.path.join(work, 'Xauthority-pipe')
os.mkfifo(fifo)
s = Server()
code = started(s, None, key_file=fifo)
need(code == 1 and s.key == b'',
     'a key file that is a pipe nobody writes into: no waiting, no key sent, answer 1: %r' % ((code, s.key),))

def full_pipe():
    """A pipe filled up with the letter x: its two ends, the one to read
    from, and the one that has no room left to write into."""
    r, w = os.pipe()
    os.set_blocking(w, False)
    try:
        while True:
            os.write(w, b'x' * 4096)
    except BlockingIOError:
        pass
    os.set_blocking(w, True)
    return r, w

cut = 'Xauthority-cut'                           # a key file cut off in the middle of its key
with open(auth_file(((b'0', COOKIE),)), 'rb') as f:
    whole = f.read()
with open(cut, 'wb') as f:
    f.write(whole[:-8])
s = Server()
code = started(s, None, key_file=cut)
need(code == 1 and s.key == b'',
     'a key file cut off 8 bytes before its key\'s end: that key not taken, with memory\'s leftovers for its '
     'end; no key sent, answer 1: %r' % ((code, s.key),))

full, w = full_pipe()                            # nobody reads it
s = Server(rounds=3)
code = started(s, None, 'watch', out=w)
os.close(full)
os.close(w)
need(code == 1 and s.sets == 3,
     'the watch, its words sent into a full pipe nobody reads: no waiting, the lines lost, the tables set '
     'each second: %r' % ((code, s.sets),))

def read_late(s):
    """Run noblue watch against the stand-in X s, its words going into a
    full pipe that is read from after 1.5 seconds. Gives back its answer
    and its lines."""
    full, w = full_pipe()
    p = subprocess.Popen([EXE, 'watch'], stdout=w, env=settings(DISPLAY=':0', NOBLUE_SOCKET=s.path,
                         XAUTHORITY=auth_file(((b'0', COOKIE),))))
    os.close(w)
    time.sleep(1.5)
    with os.fdopen(full, 'rb') as f:
        words = f.read().decode('latin1').lstrip('x').split('\n')
    code = p.wait(20)
    s.thread.join(5)
    s.sock.close()
    return code, words

code, words = read_late(Server(rounds=4))
need(code == 1 and words == [NONE_SEEN, ENDED, ''],
     'the watch, its line lost in a full pipe, then the pipe read: the same line tried again each second, '
     'so it is said once there is room: %r' % ((code, words),))

code, words = read_late(Server(rounds=4, refuse_select=True))
need(code == 1 and words == [NO_NOTICES, NONE_SEEN, ENDED, ''],
     'the watch, X refusing change notices, the line saying so lost in a full pipe, then the pipe read: it is '
     'tried again too, so it is said once there is room: %r' % ((code, words),))

screen, terminal = os.openpty()                  # a terminal whose output is stopped, as with Ctrl+S
termios.tcflow(terminal, termios.TCOOFF)
s = Server(rounds=3)
code = started(s, None, 'watch', out=terminal)
termios.tcflow(terminal, termios.TCOON)
os.close(screen)
os.close(terminal)
need(code == 1 and s.sets == 3,
     'the watch, its words sent to a terminal stopped with Ctrl+S: no waiting, the lines lost, the tables '
     'set each second: %r' % ((code, s.sets),))

s = Server(screens=3)
code, said = run(s)
need(sorted(s.set) == [0x40, 0x1040, 0x2040] and all(right(t, 256) for t in s.set.values()),
     'X with 3 screens: the tables of each set, not the first\'s alone: %r' % [hex(n) for n in sorted(s.set)])

s = Server(screens=3, pictures=1000)
code, said = run(s)
need(sorted(s.set) == [0x40, 0x1040, 0x2040],
     'a welcome of 72,212 bytes (3 screens, 1,000 kinds of picture each): read whole, the tables of '
     'each screen set: %r' % ((code, said, sorted(s.set)),))

s = Server(screens=2, rounds=2)
code, said = run(s, ((b'0', COOKIE),), 'watch')
need(s.watched == [(ROOT, 7), (ROOT + 1, 7)] and code == 1,
     'the watch, X with 2 screens: the changes of each asked for, of screens, screen drivers and outputs '
     '(1, 2 and 4): %r' % ((s.watched, code),))

s = Server(screens=2, depths_said=200)
code, said = run(s)
need(code == 1 and 'add up' in said and not s.set,
     'a screen claiming 200 depths, past the welcome\'s end: refused, answer 1: %r' % ((code, said),))

def checked(why, answer, lines, *drivers, words=(), refuse=(), server=None, spoil=None, power={},
            fail_write=None, **more):
    """One check of Linux's check. noblue is run on a stand-in card0
    with these screen drivers (and more cards, given by name). It must
    give this answer, and these lines: one, or a list. Each is without
    its "noblue: ", and "{cards}" in it stands for the folder of cards.
    Where Linux forbids ptrace, the check fails, and says so."""
    code, said = run(server or Server(), ((b'0', COOKIE),), *words, spoil=spoil, power=power,
                     fail_write=fail_write, stand_ins=dict(card0=Card(*drivers, refuse=refuse), **more))
    lines = [lines] if isinstance(lines, str) else lines
    need(code == answer and said.split('\n') == ['noblue: ' + l.format(cards=CARDS[0]) for l in lines],
         '%s: %r' % (why, (code, said)))

PASSED = '1 screen, 0 with no color table, blue at most 0'
NO_TABLE = '1 screen, 1 with no color table, blue at most 0'
UNREAD = ' cannot be opened, or will not list its screens: counted as a screen with no color table'
checked('a newer table, blue 0 in all; a screen driver showing nothing beside it; X shows 1 screen too: '
        'answer 0', 0, PASSED, driver([lut(256)]), driver([lut(256, 65535)], on=False), server=Server(lit=1))
checked('a newer table with blue in its last entry alone: found, answer 1', 1,
        '1 screen, 0 with no color table, blue at most 5', driver([lut(4096, 5, 4095)]))
checked('a newer table there but none set, the older one blue 0: no table, the older not guessed at', 1,
        NO_TABLE, driver([], old=(0,) * 256))
checked('an old card, no GAMMA_LUT among its settings: its older table, blue 0: answer 0', 0, PASSED,
        driver(old=(0,) * 256))
checked('a card that will not list its settings, its older table blue 0: GAMMA_LUT may be among them, '
        'so the older not trusted: no table, answer 1', 1, NO_TABLE,
        driver([lut(256)], old=(0,) * 256), refuse=(GETPROPERTIES,))
checked('an old card: its older table with blue in one entry: found, answer 1', 1,
        '1 screen, 0 with no color table, blue at most 9', driver(old=(0,) * 100 + (9,) + (0,) * 155))
checked('an old card with no older table either: no table, answer 1', 1, NO_TABLE, driver())
checked('a newer table of 4,097 entries, more than it holds: no table, answer 1', 1, NO_TABLE,
        driver([lut(4097)]))
checked('a newer table whose length cannot be read: no table, answer 1', 1, NO_TABLE,
        driver([lut(256)]), refuse=(GETPROPBLOB,))
checked('a setting whose name cannot be read: no table, the older not guessed at', 1, NO_TABLE,
        driver([lut(256)], old=(0,) * 256), refuse=(GETPROPERTY,))
checked('a screen driver that will not say what it shows: counted, unchecked, answer 1', 1, NO_TABLE,
        driver([lut(256)]), refuse=(GETCRTC,))
checked('a newer table swapped for one of another length between its two readings: no table, '
        'its old entries not taken for the new', 1, NO_TABLE, driver([lut(256), lut(512, 65535)]))
checked('two cards, the second\'s screen with full blue: both counted, answer 1', 1,
        '2 screens, 0 with no color table, blue at most 65535', driver([lut(256)]),
        card1=Card(driver([lut(256, 65535)])))
for size in (4, 12, 2047):
    checked('a newer table of %d bytes, not a whole number of 8-byte entries: no table, memory\'s '
            'leftovers not read for its blue' % size, 1, NO_TABLE, driver([b'\xff' * 4 + bytes(size - 4)]))
checked('the list of cards broken off after a card with blue 0: a card may be unseen, so a screen '
        'counted with no table, answer 1', 1, '2 screens, 1 with no color table, blue at most 0',
        driver([lut(256)]), spoil=2)
checked('the list of cards unreadable from its start: a screen counted with no table, answer 1', 1,
        NO_TABLE, driver([lut(256)]), spoil=1)
checked('a card of 257 screen drivers, more than it holds: counted, unchecked, named', 1,
        ['{cards}/card0' + UNREAD, NO_TABLE], *[driver([lut(256)])] * 257)
checked('a newer table with blue in its first entry alone: found, answer 1', 1,
        '1 screen, 0 with no color table, blue at most 5', driver([lut(256, 5, 0)]))
checked('an old card: its older table with blue in its first entry alone: found, answer 1', 1,
        '1 screen, 0 with no color table, blue at most 9', driver(old=(9,) + (0,) * 255))
checked('an empty newer table (0 bytes): no table, memory\'s leftovers not read for its blue', 1, NO_TABLE,
        driver([b'']))
checked('an old card whose older table has 5,000 entries, more than it holds: no table, answer 1', 1,
        NO_TABLE, driver(old=(0,) * 5000))
checked('a screen driver with 304 settings, more than it holds (256), GAMMA_LUT among the first: they '
        'cannot all be looked through, so no table, answer 1', 1, NO_TABLE, driver([lut(256)], extra=300))
B7 = '1 screen, 0 with no color table, blue at most 7'
CAME = 'blue came back since the last round: another program set a color table, or a screen came on'
checked('the watch: blue 0, then blue 7 that noblue cannot take out for two rounds, then blue 0 again: '
        'blue coming back said once, each change said once, the end when X ends', 1,
        [PASSED, CAME, B7, B7, PASSED, ENDED[8:]], driver([lut(256)] * 2 + [lut(256, 7)] * 8 + [lut(256)]),
        words=('watch',), server=Server(rounds=4))
checked('the watch, another program putting full blue back before every round: blue coming back said, '
        'once, for as long as it goes on', 1, [PASSED, CAME, PASSED, ENDED[8:]],
        driver(([lut(256)] * 2 + [lut(256, 65535)] * 2) * 3), words=('watch',), server=Server(rounds=3))
checked('the watch, a night light that put full blue back once, and is then steady: said once, then the '
        'pass line once again alone, then nothing more', 1, [PASSED, CAME, PASSED, PASSED, ENDED[8:]],
        driver([lut(256)] * 2 + [lut(256, 65535)] * 2 + [lut(256)]), words=('watch',), server=Server(rounds=4))
checked('the watch, its first line failing to be written: not taken as said, so said in the next round', 1,
        [PASSED, ENDED[8:]], driver([lut(256)]), words=('watch',), server=Server(rounds=2), fail_write=1)
checked('a card that will not take back the master role, as when noblue never had it: that answer '
        'passed by, answer 0', 0, PASSED, driver([lut(256)]), refuse=(DROP_MASTER,))
checked('X shows 2 screens, Linux finds 1, with blue 0: the one Linux cannot see counted as a screen with '
        'no table, answer 1', 1, '2 screens, 1 with no color table, blue at most 0', driver([lut(256)]),
        server=Server(sizes=(256, 256), lit=2))
checked('a second card Linux says is asleep, but showing full blue (which a sleeping card cannot): not '
        'looked at, but X shows 2 screens, so the check fails, answer 1', 1,
        '2 screens, 1 with no color table, blue at most 0', driver([lut(256)]),
        card1=Card(driver([lut(256, 65535)])), power=dict(card1='suspended'), server=Server(sizes=(256, 256), lit=2))

def odd(why, test, server, **more):
    """One more check with stand-in cards: card0, showing blue 0, and
    card1, showing nothing. test is given noblue's answer and words."""
    code, said = run(server, stand_ins=dict(card0=Card(driver([lut(256)])), card1=Card(driver([lut(256)], on=False))),
                     **more)
    need(test(code, said.split('\n')), '%s: %r' % (why, (code, said, OPENED)))

odd('card1 asleep ("suspended"), card0 just going to sleep ("suspending"): card1 not opened, so not woken; '
    'card0 looked at; answer 0', lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED]
    and OPENED == ['card0'], Server(lit=1), power=dict(card0='suspending', card1='suspended'))
odd('card0\'s sleep file holding ten other bytes ("suspender" and its line\'s end): only "suspended" means '
    'asleep, so card0 is looked at; answer 0', lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED]
    and sorted(OPENED) == ['card0', 'card1'], Server(lit=1), power=dict(card0='suspender'))
odd('X refuses a table, and Linux finds blue 0: both said, answer 1',
    lambda code, lines: code == 1 and lines == [REFUSED, 'noblue: ' + PASSED], Server(refuse_first=True, lit=1))
s = Server()
odd('started with file number 0 closed, and /dev/null cannot be opened: said, answer 1, X not even asked',
    lambda code, lines: code == 1 and lines == ['noblue: /dev/null cannot be opened'] and s.key is None, s,
    no_null=True, closed=(0,))
odd('0, 1 and 2 all open, and /dev/null cannot be opened: not needed, so noblue goes on, answer 0',
    lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED], Server(lit=1), no_null=True)
odd('started with file number 2 closed: it gets /dev/null, so X\'s socket gets a number above 2, answer 0',
    lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED] and len(SOCKETS) == 1 and SOCKETS[0] > 2,
    Server(lit=1), closed=(2,))
odd('card1 gone between the listing and the opening ("no such file"): no card, nothing counted, answer 0',
    lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED], Server(lit=1), fail_open=dict(card1=2))
odd('card1 there, but not to be opened ("not allowed"): named, counted as a screen with no table, answer 1',
    lambda code, lines: code == 1 and len(lines) == 2 and lines[0].endswith('/card1' + UNREAD)
    and lines[1] == 'noblue: 2 screens, 1 with no color table, blue at most 0', Server(lit=1),
    fail_open=dict(card1=13))

def no_screen_part(why, test, server):
    """One more check: card0 showing blue 0, and card1 answering "not
    supported" to the list of its screen drivers, as a card with no
    screen part does, or NVIDIA's own driver."""
    code, said = run(server, stand_ins=dict(card0=Card(driver([lut(256)])),
                                            card1=Card(driver([lut(256)]), refuse=(GETRESOURCES,), error=95)))
    need(test(code, said.split('\n')), '%s: %r' % (why, (code, said)))

no_screen_part('card1 "not supported": counted as no screens, not named; X shows 1 screen; answer 0',
               lambda code, lines: code == 0 and lines == ['noblue: ' + PASSED], Server(lit=1))
no_screen_part('card1 "not supported", but X shows 2 screens: the one Linux cannot see counted as a screen '
               'with no table, answer 1', lambda code, lines: code == 1
               and lines == ['noblue: 2 screens, 1 with no color table, blue at most 0'], Server(sizes=(256, 256), lit=2))

class Failing(Card):
    """A stand-in card that refuses to list its screen drivers the times
    bad says (it is given the count, 1 for the first time asked)."""
    lists = 0
    def __init__(self, bad, *drivers):
        super().__init__(*drivers)
        self.bad = bad
    def answer(self, request, block, mem):
        if request == GETRESOURCES:
            self.lists += 1
            if self.bad(self.lists):
                return -13
        return super().answer(request, block, mem)

for bad, lines, why in ((lambda n: n > 1, [PASSED, '{cards}/card0' + UNREAD, NO_TABLE, ENDED[8:]],
                         'a card that fails from its second round on: named then, counted, said once'),
                        (lambda n: n == 3, [PASSED, '{cards}/card0' + UNREAD, NO_TABLE, PASSED, ENDED[8:]],
                         'a card that fails once, in the second round\'s last look: named then, and no '
                         'longer named once it is fine again')):
    code, said = run(Server(rounds=3, lit=1), ((b'0', COOKIE),), 'watch',
                     stand_ins=dict(card0=Failing(bad, driver([lut(256)]))))
    need(code == 1 and said.split('\n') == ['noblue: ' + l.format(cards=CARDS[0]) for l in lines],
         'the watch, %s: %r' % (why, (code, said)))

need(len(OPENINGS) > 15 and set(OPENINGS) == {0},
     'every stand-in card, in every run above, opened for reading only: %d openings, kinds %r'
     % (len(OPENINGS), sorted(set(OPENINGS))))
need(len(FIRSTS) == len(OPENINGS) and set(FIRSTS) == {DROP_MASTER},
     'every stand-in card, in every run above, first asked to take back the master role: %d of %d, '
     'asked %r' % (len(FIRSTS), len(OPENINGS), sorted(hex(n) for n in set(FIRSTS))))

need(not REAL and OPENINGS, 'no run above tried to open this computer\'s own cards, or Linux\'s files about '
     'them (and stand-in cards were opened, so the runs were watched): %r' % REAL)

shutil.rmtree(work, ignore_errors=True)
print('%d checks, %d failed' % (checks, fails))
sys.exit(1 if fails else 0)
