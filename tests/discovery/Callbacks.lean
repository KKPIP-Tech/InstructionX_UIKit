/- 两个单独组合键。注册、刷新、禁用、重新启用都是公开操作。
   用添加信号连接一次性的宿主状态更新。检查整个调用返回后的绑定集合。
   映射见 desktop/commands.py set_enabled 和 desktop/shortcuts.py refresh、_clear_shortcuts。
   只观察原始启用状态、管理器公开引用以及宿主实际启用项。 -/
namespace Subject
open InvariantSearch

structure State where
  enabledA : Bool := true
  enabledB : Bool := true
  ownedA : Bool := true
  ownedB : Bool := true
  liveA : Nat := 1
  liveB : Nat := 1
  listener : Nat := 0
  deriving DecidableEq, Hashable

def start (s : State) : State :=
  {s with ownedA := false, ownedB := false,
          liveA := s.liveA - s.ownedA.toNat, liveB := s.liveB - s.ownedB.toNat}

def install (s : State) (a : Bool) : State :=
  if a then {s with ownedA := true, liveA := s.liveA+1}
  else {s with ownedB := true, liveB := s.liveB+1}

-- 每次只让宿主接收一次通知，故内层添加不会触发相同监听器。
def plain (s : State) : State :=
  let t := start s
  let u := if s.enabledA then install t true else t
  if s.enabledB then install u false else u

def update (s : State) (a : Bool) : State :=
  let u := {s with listener := 0}
  if a then
    if s.enabledA then plain {u with enabledA := false} else u
  else
    if s.enabledB then plain {u with enabledB := false} else u

def added (s : State) (a : Bool) : State :=
  let t := install s a
  if s.listener = 1 ∧ a then update t true
  else if s.listener = 2 ∧ a then update t false
  else if s.listener = 3 ∧ !a then update t true
  else if s.listener = 4 ∧ !a then update t false
  else t

def refresh (s : State) : State :=
  let snap := s
  let t := start s
  let u := if snap.enabledA then added t true else t
  if snap.enabledB then added u false else u

def step (s : State) : Nat → Option State
  | 0 => some (refresh s)
  | 1 => some (refresh {s with enabledA := !s.enabledA})
  | 2 => some (refresh {s with enabledB := !s.enabledB})
  | 3 => some {s with listener := 0}
  | k+4 => if k < 4 then some {s with listener := k+1} else none

def violates (s : State) : Bool :=
  s.liveA != s.enabledA.toNat || s.liveB != s.enabledB.toNat ||
  s.ownedA != s.enabledA || s.ownedB != s.enabledB

def model : Model State :=
  ⟨{},["refresh","toggleA","toggleB","cancel","AA","AB","BA","BB"],step,violates⟩

def view (s : State) :=
  [s.enabledA.toNat,s.enabledB.toNat,s.ownedA.toNat,s.ownedB.toNat,s.liveA,s.liveB,s.listener]

-- 单一重建者策略的两个局部性质。外层在回调均返回且状态稳定后取得最新需要的注册表，
-- 期间不允许嵌套者另装一份。这里只证明最后一次重建和随后释放，不承诺回调终止。
def managed (s : State) : Prop :=
  s.liveA = s.ownedA.toNat ∧ s.liveB = s.ownedB.toNat

def settle (s : State) (a b : Bool) : State :=
  plain {s with enabledA := a, enabledB := b}

theorem latest_and_close (s : State) (a b : Bool) (h : managed s) :
    let t := settle s a b
    (t.enabledA = a ∧ t.enabledB = b) ∧ violates t = false ∧ managed t ∧
    (start t).liveA = 0 ∧ (start t).liveB = 0 := by
  obtain ⟨ha,hb⟩ := h
  cases a <;> cases b <;>
    simp [settle, plain, start, install, managed, violates, ha, hb]

-- 如果已有失管绑定，只重建字典内的项并不能收回它。对任意额外数量和目标开关成立。
theorem leak_persists (s : State) (a b : Bool) :
    let t := start (settle s a b)
    t.liveA = (start s).liveA ∧ t.liveB = (start s).liveB := by
  cases a <;> cases b <;> simp [settle, plain, start, install]

#print axioms latest_and_close
#print axioms leak_persists
end Subject
