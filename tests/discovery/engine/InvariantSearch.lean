import Lean.Data.Json
import Std.Data.HashSet

/- 通用有限动作模型。动作下标是非负整数，标签只用于阅读。
   实现步和违规判据分别定义。搜索负责提出候选，见证定理只依赖独立轨迹解释器。 -/
namespace InvariantSearch

structure Model (S : Type) where
  initial : S
  labels : List String
  step : S → Nat → Option S
  violates : S → Bool

variable {S : Type}

def follow (m : Model S) (s : S) (i : Nat) : Option S :=
  if i < m.labels.length then m.step s i else none

def run (m : Model S) (s : S) : List Nat → Option S
  | [] => some s
  | i :: rest => (follow m s i).bind fun t => run m t rest

def certificate (m : Model S) (ids : List Nat) : Bool :=
  match run m m.initial ids with
  | some s => m.violates s
  | none => false

inductive Reaches (m : Model S) : S → Prop
  | init : Reaches m m.initial
  | next {s t : S} {i : Nat} (before : Reaches m s) (transition : follow m s i = some t) :
      Reaches m t

def Safe (m : Model S) : Prop := ∀ s, Reaches m s → m.violates s = false

theorem reached (m : Model S) (ids : List Nat) (s t : S) (hs : Reaches m s)
    (ok : run m s ids = some t) : Reaches m t := by
  induction ids generalizing s with
  | nil =>
    simp [run] at ok
    exact ok ▸ hs
  | cons i rest ih =>
    cases h : follow m s i with
    | none => simp [run,h] at ok
    | some u =>
      exact ih u (.next hs h) (by simpa [run,h] using ok)

-- 可单独编译并检查此定理的实例。即使搜索实现错误，也必须从初态重走完整输入。
theorem refute {m : Model S} {ids : List Nat}
    (hit : certificate m ids = true) : ¬ Safe m := by
  intro ok
  unfold certificate at hit
  cases h : run m m.initial ids with
  | none => simp [h] at hit
  | some t => simp [h,ok t (reached m ids _ t .init h)] at hit

theorem inductiveSafety (m : Model S) (inv : S → Prop) (start : inv m.initial)
    (step : ∀ s t i, inv s → follow m s i = some t → inv t)
    (exclude : ∀ s, inv s → m.violates s = false) : Safe m := by
  intro s h
  apply exclude
  induction h with
  | init => exact start
  | next _ tr ih => exact step _ _ _ ih tr

-- 可选的小范围穷尽证明。独立于哈希表和搜索器，直接递归检查全部可执行动作。
def checkTo (m : Model S) (s : S) : Nat → Bool
  | 0 => !(m.violates s)
  | d+1 => !(m.violates s) && (List.range m.labels.length).all fun i =>
      match follow m s i with
      | none => true
      | some t => checkTo m t d

theorem soundTo (m : Model S) (s : S) (d : Nat) (ok : checkTo m s d = true)
    (ids : List Nat) (t : S) (len : ids.length ≤ d) (ran : run m s ids = some t) :
    m.violates t = false := by
  induction d generalizing s ids with
  | zero =>
    have h : ids = [] := by simpa using len
    subst ids
    simp [run] at ran
    subst t
    simpa [checkTo] using ok
  | succ d ih =>
    simp only [checkTo,Bool.and_eq_true,Bool.not_eq_true',List.all_eq_true] at ok
    cases ids with
    | nil =>
      simp [run] at ran
      exact ran ▸ ok.1
    | cons i rest =>
      cases h : follow m s i with
      | none => simp [run,h] at ran
      | some u =>
        have hi : i < m.labels.length := by
          apply Classical.byContradiction
          intro bad
          simp [follow,bad] at h
        have next := ok.2 i (List.mem_range.mpr hi)
        simp only [h] at next
        exact ih u next rest (by simpa using len) (by simpa [run,h] using ran)

def Bounded (m : Model S) (d : Nat) : Prop :=
  ∀ ids t, List.length ids ≤ d → run m m.initial ids = some t → m.violates t = false

theorem bounded {m : Model S} {d : Nat} (ok : checkTo m m.initial d = true) : Bounded m d :=
  soundTo m _ _ ok

structure Observation where
  states : List (List Nat)
  rejected : Option Nat
  deriving Lean.ToJson

-- 用输入本身重放。保留初态、每个后继以及从 1 开始的首个不能执行的动作。
def observe (m : Model S) (view : S → List Nat) (ids : List Nat) : Observation := Id.run do
  let mut s := m.initial
  let mut out := [view s]
  for i in ids do
    let some t := follow m s i | return ⟨out.reverse,some out.length⟩
    out := view t :: out
    s := t
  return ⟨out.reverse,none⟩

structure Limits where
  depth : Nat := 8
  states : Nat := 10000
  attempts : Nat := 100000
  deriving Lean.ToJson

structure Report where
  status : String
  reason : String
  limits : Limits
  states : Nat
  attempts : Nat
  enabled : Nat
  deepest : Nat
  remaining : Nat
  trace : List Nat
  labels : List String
  deriving Lean.ToJson

-- 以广度优先生成候选。预算限制包含禁用动作的尝试；未完成的层不计入已检深度保证。
def search [BEq S] [Hashable S] (m : Model S) (b : Limits := {}) : Report := Id.run do
  let mut seen : Std.HashSet S := (∅ : Std.HashSet S).insert m.initial
  let mut frontier : Array (S × List Nat) := #[(m.initial,[])]
  let mut calls := 0
  let mut enabled := 0
  let mut deepest := 0
  if m.violates m.initial then
    return ⟨"counterexample","initial",b,1,0,0,0,0,[],m.labels⟩
  if b.depth == 0 || b.states == 0 || b.attempts == 0 || m.labels.isEmpty then
    return ⟨"inconclusive","empty_bound",b,1,0,0,0,1,[],m.labels⟩
  for depth in [:b.depth] do
    let mut next : Array (S × List Nat) := #[]
    for (s,previous) in frontier do
      for i in [:m.labels.length] do
        if calls ≥ b.attempts then
          return ⟨"inconclusive","attempts",b,seen.size,calls,enabled,deepest,
                  0,[],m.labels⟩
        calls := calls+1
        let some t := follow m s i | continue
        enabled := enabled+1
        if seen.contains t then continue
        if seen.size ≥ b.states then
          return ⟨"inconclusive","states",b,seen.size,calls,enabled,deepest,
                  0,[],m.labels⟩
        seen := seen.insert t
        deepest := depth+1
        let path := i :: previous
        if m.violates t then
          return ⟨"counterexample","observed",b,seen.size,calls,enabled,deepest,
                  0,path.reverse,m.labels⟩
        next := next.push (t,path)
    frontier := next
    if frontier.isEmpty then break
  if seen.size == 1 then
    return ⟨"inconclusive","no_change",b,1,calls,enabled,0,0,[],m.labels⟩
  return ⟨"bounded_clear",if frontier.isEmpty then "frontier_empty" else "depth",b,
          seen.size,calls,enabled,deepest,frontier.size,[],m.labels⟩

end InvariantSearch
