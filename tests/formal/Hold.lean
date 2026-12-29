/- 用户按住确认。只抽象可操作状态和终态次数。
   resume 为回落后尚余的等效毫秒，last 为上一帧真正画出的进度。
   非线性缓动的外推不在定理范围内，回放只取可精确对齐的中点和端点。 -/
namespace IXHold

inductive Phase where
  | idle
  | held (device resume last : Nat)
  | returning (base : Nat)
  | done
  deriving DecidableEq

structure State where
  phase : Phase := .idle
  starts : Nat := 0
  confirmed : Nat := 0
  cancelled : Nat := 0
  reset : Nat := 0
  deriving DecidableEq

inductive User where
  | press (device wait : Nat)
  | release (device elapsed : Nat)
  | tick (elapsed : Nat)
  | interrupt
  | reset
  | repeatKey

structure Config where
  reduced : Bool
  callback : Nat  -- 0 保持完成，1 进度满时重置，2 确认回调内重置
  duration : Nat

def active : Phase → Nat
  | .held .. => 1
  | _ => 0

def Inv (s : State) : Prop :=
  s.confirmed + s.cancelled + s.reset + active s.phase = s.starts

def finish (p : Config) (s : State) : State :=
  if p.callback = 1 then {s with phase := .idle, reset := s.reset+1}
  else {s with phase := if p.callback = 2 then .idle else .done, confirmed := s.confirmed+1}

def decay (base wait : Nat) : Nat :=
  if wait = 0 then base else if wait = 120 then base / 2 else 0

def step (p : Config) (s : State) (e : User) : State :=
  match e, s.phase with
  | .press d _, .idle => {s with phase := .held d 0 0, starts := s.starts+1}
  | .press d w, .returning base =>
    let left := decay base w
    {s with phase := .held d left left, starts := s.starts+1}
  | .release d t, .held owner fromMs last =>
    if d ≠ owner then s
    else if p.duration ≤ fromMs+t then finish p s
    else {s with phase := if p.reduced then .idle else .returning last, cancelled := s.cancelled+1}
  | .tick t, .held owner fromMs _ =>
    if p.duration ≤ fromMs+t then finish p s
    else {s with phase := .held owner fromMs (fromMs+t)}
  | .interrupt, .held .. => {s with phase := .idle, cancelled := s.cancelled+1}
  | .interrupt, .returning _ => {s with phase := .idle}
  | .reset, _ => {s with phase := .idle, reset := s.reset + active s.phase}
  | _, _ => s

theorem empty : Inv {} := rfl

theorem step_inv (p : Config) (s : State) (e : User) (h : Inv s) : Inv (step p s e) := by
  obtain ⟨phase, a, b, c, r⟩ := s
  cases e <;> cases phase <;> simp [Inv, step, active, finish] at *
  all_goals (repeat' split) <;> (try contradiction) <;> (try dsimp) <;> omega

theorem all_inputs (p : Config) (events : List User) (s : State) (h : Inv s) :
    Inv (events.foldl (step p) s) := by
  induction events generalizing s with
  | nil => exact h
  | cons e es ih => exact ih _ (step_inv p s e h)

theorem at_most_once_per_press (p : Config) (events : List User) :
    let result := events.foldl (step p) {}
    result.confirmed + result.cancelled ≤ result.starts := by
  have h := all_inputs p events {} empty
  simp only [Inv] at h
  dsimp
  omega

def NoPress : User → Prop
  | .press .. => False
  | _ => True

theorem terminal_until_press (p : Config) (s : State) (events : List User)
    (inactive : active s.phase = 0) (rest : ∀ e ∈ events, NoPress e) :
    (events.foldl (step p) s).confirmed = s.confirmed := by
  induction events generalizing s with
  | nil => rfl
  | cons e es ih =>
    have off := rest e (by simp)
    have hold : active (step p s e).phase = 0 ∧ (step p s e).confirmed = s.confirmed := by
      obtain ⟨ph,a,b,c,r⟩ := s
      cases ph <;> cases e <;> simp [active, NoPress, step] at *
    exact (ih _ hold.1 (fun t ht => rest t (List.mem_cons_of_mem e ht))).trans hold.2

theorem late_release (p : Config) (s : State) (device elapsed : Nat) :
    step p (step p s .interrupt) (.release device elapsed) = step p s .interrupt := by
  cases s with
  | mk phase a b c r => cases phase <;> rfl

theorem foreign_release (p : Config) (s : State) (a b elapsed credit last : Nat) (ne : a ≠ b) :
    step p {s with phase := .held b credit last} (.release a elapsed) =
      {s with phase := .held b credit last} := by simp [step, ne]

theorem successful_hold (p : Config) (s : State) (d t credit last : Nat)
    (reached : p.duration ≤ credit + t) (live : p.callback ≠ 1) :
    (step p {s with phase := .held d credit last} (.release d t)).confirmed = s.confirmed + 1 := by
  simp [step, finish, reached, live]

theorem early_release (p : Config) (s : State) (d t credit last : Nat)
    (early : credit + t < p.duration) :
    (step p {s with phase := .held d credit last} (.release d t)).confirmed = s.confirmed := by
  simp [step, Nat.not_le_of_lt early]

theorem intercept (p : Config) (s : State) (h : p.callback = 1) :
    (finish p s).confirmed = s.confirmed ∧ (finish p s).phase = .idle := by
  simp [finish, h]

theorem continue_halfway :
    ([.press 1 0, .tick 400, .release 1 400, .press 2 120, .release 2 600] : List User).foldl
      (step ⟨false,0,800⟩) {} = ⟨.done,2,1,1,0⟩ := by decide

def observe (s : State) : List Nat :=
  let phase := match s.phase with
    | .idle => 0
    | .held .. => 1
    | .returning .. => 2
    | .done => 3
  [phase, active s.phase, s.confirmed, s.cancelled]

def parse (s : State) : List Nat → Option User
  | [1,d,w] => if 0 < d ∧ d ≤ 4 ∧ (w = 0 ∨ w = 120 ∨ w ≥ 240)
      then some (.press d w) else none
  | [2,d,t] => if 0 < d ∧ d ≤ 4 then some (.release d t) else none
  | [3,t] => if active s.phase = 1 then some (.tick t) else none
  | [4,k] => if k < 3 then some .interrupt else none
  | [5] => some .reset
  | [6] => some .repeatKey
  | _ => none

def walk (p : Config) (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some [observe s]
  | row :: rows => do
    let e ← parse s row
    return observe s :: (← walk p (step p s e) rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [reduced, cb, k+1] :: rows =>
    if reduced ≤ 1 ∧ cb ≤ 2 then walk ⟨reduced == 1, cb, k+1⟩ {} rows else none
  | _ => none

def cases : List (List (List Nat)) :=
  [0,1].flatMap fun reduced =>
    [1,2,3,4].flatMap fun d =>
      [0,799,800,801].map fun ms =>
        [[reduced,0,800],[1,d,0],[2,d,ms],[2,d,ms],[5],[1,d,0],[4,1],[2,d,900]]

#print axioms empty
#print axioms step_inv
#print axioms all_inputs
#print axioms at_most_once_per_press
#print axioms terminal_until_press
#print axioms late_release
#print axioms foreign_release
#print axioms successful_hold
#print axioms early_release
#print axioms intercept
#print axioms continue_halfway

end IXHold
