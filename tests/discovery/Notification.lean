/- docs/CHARTS.md 描述暂停保留读数、收到新批后追到最新，applied 通知应用状态。
   仅一写入者、单行有效快照。每次提交后等正常的队列派发，断流等待由定时器完成。
   允许宿主收到 stale_changed 时在同一 GUI 线程暂停或恢复，也可手动切换。
   对照 charts/channel.py 的 set_paused、_timeout、_install_batch 和 _flush。 -/
namespace Subject
open InvariantSearch

structure State where
  received : Nat := 0
  pending : Nat := 0
  visible : Nat := 0
  paused : Bool := false
  stale : Bool := false
  onSilence : Bool := false
  onResume : Bool := false
  commits : Nat := 0
  notified : Nat := 0
  lastSignal : Nat := 0
  deriving DecidableEq, Hashable

def commit (s : State) (value : Nat) :=
  {s with pending := 0, visible := value, commits := s.commits + 1}

def notify (fromCount : Nat) (s : State) :=
  if fromCount = s.commits then s
  else {s with notified := s.notified + 1, lastSignal := s.visible}

def pause (s : State) (value : Bool) : State :=
  if s.paused = value then s
  else
    let t := {s with paused := value}
    if value || s.pending == 0 then t
    else notify s.commits (commit t s.pending)

def silence (s : State) : State :=
  if s.received == 0 || s.stale then s
  else
    let t := {s with stale := true}
    if s.onSilence then pause t true else t

def incoming (s : State) : State :=
  let k := s.received+1
  let t := if s.paused then {s with pending := k} else commit s k
  let u := {t with received := k, stale := false}
  let v := if s.stale && s.onResume then pause u false else u
  notify s.commits v

def step (s : State) : Nat → Option State
  | 0 => some (incoming s)
  | 1 => some (silence s)
  | 2 => some (pause s true)
  | 3 => some (pause s false)
  | 4 => some {s with onSilence := true, onResume := true}
  | 5 => some {s with onSilence := false, onResume := false}
  | 6 => some {s with onSilence := false, onResume := true}
  | _ => none

-- 判据取每个外部步骤静止时的实际提交数与通知数，同一提交应只收到一次应用通知。
def violates (s : State) : Bool :=
  s.commits != s.notified || s.lastSignal != s.visible ||
  (!s.paused && s.received != s.visible)

def model : Model State :=
  ⟨{}, ["sample","silence","pause","resume","auto","manual","follow"], step, violates⟩

def view (s : State) :=
  [s.received, s.pending, s.visible, s.paused.toNat, s.stale.toNat, s.onSilence.toNat,
   s.onResume.toNat, s.commits, s.notified, s.lastSignal]

-- 独立于搜索深度。任意计数下，有暂存且恢复的内层提交完成后，外层仍观察到同一次计数变化。
theorem nested_delivery (s : State) (held : s.paused = true)
    (late : s.stale = true) (resume : s.onResume = true) :
    let t := incoming s
    t.visible = s.received+1 ∧ t.commits = s.commits+1 ∧ t.notified = s.notified+2 := by
  simp [incoming, notify, pause, commit, held, late, resume]

-- 假设所有末端通知通过同一出口，并在回调前登记已报告的代号。这里只核验单步过滤，
-- 不改变所回放的生产实现，也不假定任意回调里都没有新的提交。
def emitOnce (last current : Nat) : Nat × Nat :=
  if last < current then (current, 1) else (last, 0)

theorem fresh_once (last current : Nat) (h : last < current) :
    let result := emitOnce last current
    result = (current,1) ∧ emitOnce result.1 current = (current,0) := by
  simp [emitOnce,h]

#print axioms nested_delivery
#print axioms fresh_once
end Subject
