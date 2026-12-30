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
  marker : Nat := 0
  notified : Nat := 0
  lastSignal : Nat := 0
  deriving DecidableEq, Hashable

def commit (s : State) (value : Nat) :=
  {s with pending := 0, visible := value, commits := s.commits + 1}

def notify (fromCount : Nat) (s : State) :=
  if fromCount = s.commits ∨ s.commits ≤ s.marker then s
  else {s with marker := s.commits, notified := s.notified + 1, lastSignal := s.visible}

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

-- 单一快照源应用完成后，标记、提交与通知次数一致。
-- 有未提交的快照时读数可停在旧位置，等待恢复；并非每个接收包都要触发通知。
def Consistent (s : State) : Prop :=
  s.commits = s.marker ∧ s.commits = s.notified ∧ s.lastSignal = s.visible ∧
  (s.pending = 0 → s.visible = s.received) ∧
  (s.pending ≠ 0 → s.paused = true ∧ s.pending = s.received)

theorem idempotent (s : State) (outer : Nat) :
    notify outer (notify outer s) = notify outer s := by
  unfold notify
  split <;> simp_all

theorem nested_once (s : State) (h : Consistent s) (held : s.paused = true)
    (late : s.stale = true) (resume : s.onResume = true) :
    let t := incoming s
    t.visible = s.received+1 ∧ t.commits = s.commits+1 ∧ t.notified = s.notified+1 := by
  simp [incoming, notify, pause, commit, held, late, resume, ← h.1, Nat.not_succ_le_self]

theorem pause_ok (s : State) (v : Bool) (h : Consistent s) :
    Consistent (pause s v) := by
  obtain ⟨hm,hn,hl,hlive,hpend⟩ := h
  by_cases empty : s.pending = 0
  · have hv := hlive empty
    cases v <;> cases hp : s.paused <;>
      simp [Consistent,pause,hp,empty,← hm,← hn,hl,hv]
  · obtain ⟨hp,hv⟩ := hpend empty
    cases v
    · have nz : s.received ≠ 0 := by omega
      simp [Consistent,pause,notify,commit,hp,← hm,← hn,hv,nz,Nat.not_succ_le_self]
    · simp [Consistent,pause,hp,empty,← hm,← hn,hl]
      exact hv

theorem silence_ok (s : State) (h : Consistent s) :
    Consistent (silence s) := by
  unfold silence
  split
  · exact h
  split
  · exact pause_ok _ _ h
  · exact h

theorem incoming_ok (s : State) (h : Consistent s) : Consistent (incoming s) := by
  obtain ⟨hm,hn,hl,_,_⟩ := h
  cases hp : s.paused <;> cases hs : s.stale <;> cases hr : s.onResume <;>
    simp [incoming,Consistent,notify,commit,pause,hp,hs,hr,← hm,← hn,hl,Nat.not_succ_le_self]

theorem safe : Safe model := by
  apply inductiveSafety model Consistent
  · simp [model,Consistent]
  · intro s t i h tr
    simp only [follow, model] at tr
    split at tr
    · match i with
      | 0 => simp [step] at tr; subst t; exact incoming_ok _ h
      | 1 => simp [step] at tr; subst t; exact silence_ok _ h
      | 2 | 3 => simp [step] at tr; subst t; exact pause_ok _ _ h
      | 4 | 5 | 6 => simp [step] at tr; subst t; exact h
      | _+7 => simp [step] at tr
    · contradiction
  · intro s h
    obtain ⟨_,hn,hl,hlive,hpend⟩ := h
    by_cases empty : s.pending = 0
    · simp [model,violates,hn,hl,hlive empty]
    · simp [model,violates,hn,hl,(hpend empty).1]

#print axioms idempotent
#print axioms nested_once
#print axioms pause_ok
#print axioms silence_ok
#print axioms incoming_ok
#print axioms safe
end Subject
