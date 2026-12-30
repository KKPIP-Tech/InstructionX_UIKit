/- 每次选源产生新一代。首个包和重新送达同一个包使用同一通道。
   图表保留最后的完整内容。视频入口按提交顺序合并，允许倒放。
   此处只在主动处理通知的步骤消费。未假设 Qt 最终必然安排绘制。 -/
namespace IXFeed

structure Policy where
  hold : Bool
  repeatable : Bool

structure Frame where
  epoch : Nat
  value : Nat
  deriving DecidableEq

structure State where
  epoch : Nat
  seen : Bool
  pending : Option Frame
  shown : Option Frame
  deriving DecidableEq

inductive Event where
  | select | reopen
  | post (f : Frame)
  | drain

def init (p : Policy) : State :=
  ⟨0, false, none, if p.hold then some ⟨0,0⟩ else none⟩

def accept (p : Policy) (s : State) (f : Frame) : Bool :=
  f.epoch != 0 && f.epoch == s.epoch && (p.repeatable || !s.seen)

def step (p : Policy) (s : State) : Event → State
  | .select => ⟨s.epoch + 1, false, none, if p.hold then s.shown else none⟩
  | .reopen => ⟨s.epoch + 1, false, none, s.shown⟩
  | .post f => if accept p s f then {s with pending := some f, seen := true} else s
  | .drain => match s.pending with
    | none => s
    | some f => {s with pending := none, shown := some f}

def Inv (s : State) : Prop :=
  (∀ f, s.pending = some f → f.epoch = s.epoch) ∧
  (∀ f, s.shown = some f → f.epoch ≤ s.epoch)

theorem init_inv (p : Policy) : Inv (init p) := by
  cases p with
  | mk hold rep => cases hold <;> simp [Inv, init]

theorem step_inv (p : Policy) (s : State) (e : Event) (h : Inv s) :
    Inv (step p s e) := by
  obtain ⟨q, v⟩ := h
  cases e with
  | select =>
    simp only [step, Inv]
    refine ⟨by simp, ?_⟩
    intro f hf
    split at hf
    · exact Nat.le.step (v f hf)
    · contradiction
  | reopen =>
    exact ⟨by simp [step], fun f hf => Nat.le.step (v f hf)⟩
  | post f =>
    simp only [step]
    split
    · rename_i ok
      simp [accept] at ok
      exact ⟨by simp [ok.1.2], v⟩
    · exact ⟨q, v⟩
  | drain =>
    simp only [step]
    split
    · exact ⟨q, v⟩
    · rename_i f hf
      exact ⟨by simp, by simp [q f hf]⟩

theorem all_prefixes (p : Policy) (s : State) (h : Inv s) (events : List Event) :
    Inv (events.foldl (step p) s) := by
  induction events generalizing s with
  | nil => exact h
  | cons e es ih => exact ih _ (step_inv p s e h)

theorem stale_unchanged (p : Policy) (s : State) (f : Frame) (h : f.epoch ≠ s.epoch) :
    step p s (.post f) = s := by
  simp [step, accept, h]

theorem only_current_can_replace (p : Policy) (s : State) (h : Inv s)
    (f : Frame) (e : Event) (after : (step p s e).shown = some f)
    (changed : s.shown ≠ some f) : f.epoch = s.epoch := by
  cases e <;> simp only [step] at after
  · split at after <;> contradiction
  · exact False.elim (changed after)
  · split at after <;> contradiction
  · split at after
    · contradiction
    · rename_i g hg
      simp at after
      subst g
      exact h.1 f hg

theorem switch_discards_pending (p : Policy) (s : State) :
    step p (step p s .select) .drain = step p s .select := by
  simp [step]

theorem delivery_progress (p : Policy) (s : State) (f : Frame) (ok : accept p s f = true) :
    (step p (step p s (.post f)) .drain).shown = some f := by
  simp [step, ok]

theorem first_after_switch (p : Policy) (s : State) (value : Nat) :
    accept p (step p s .select) ⟨s.epoch + 1, value⟩ = true := by
  simp [accept, step]

theorem held_not_resubmitted (p : Policy) (s : State) (h : p.hold = true) :
    (step p s .select).shown = s.shown := by
  simp [step, h]

theorem no_hold (p : Policy) (s : State) (h : p.hold = false) :
    (step p s .select).shown = none := by simp [step, h]

-- epoch 是入口的创建序号。同一素材和外部世代上重开入口仍有不同身份。
theorem reopen_keeps_still (p : Policy) (s : State) :
    (step p s .reopen).shown = s.shown ∧
    (step p s .reopen).pending = none ∧
    (step p s .reopen).epoch ≠ s.epoch := by simp [step]

theorem duplicate_policy (p : Policy) (s : State) (h : s.seen = true)
    (hp : 0 < s.epoch) (value : Nat) : accept p s ⟨s.epoch, value⟩ = p.repeatable := by
  simp [accept, h, Nat.ne_of_gt hp]

theorem reverse_frame (p : Policy) (s : State) (h : p.repeatable = true)
    (hp : 0 < s.epoch) (a b : Nat) :
    (step p (step p (step p s (.post ⟨s.epoch, a⟩)) (.post ⟨s.epoch, b⟩)) .drain).shown =
    some ⟨s.epoch, b⟩ := by
  simp [step, accept, h, Nat.ne_of_gt hp]

def observe (s : State) (answer : Nat) : List Nat :=
  match s.shown with
  | none => [answer, 0, 0]
  | some f => [answer, f.epoch + 1, f.value]

def parse (p : Policy) (s : State) : List Nat → Option Event
  | [1] => some .select
  | [2, n, value] => if n > 0 ∧ n ≤ s.epoch ∧ (p.repeatable = true ∨ value = n)
      then some (.post ⟨n,value⟩) else none
  | [3] => some .drain
  | [4] => if p.repeatable = true ∧ s.epoch > 0 then some .reopen else none
  | _ => none

def walk (p : Policy) (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some []
  | row :: rows => do
    let e ← parse p s row
    let answer := match e with
      | .post f => if accept p s f then 1 else 2
      | _ => 0
    let next := step p s e
    return observe next answer :: (← walk p next rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [kind] :: rows => do
    if kind > 3 then none else
      let p : Policy := ⟨kind == 0, kind == 1⟩
      return observe (init p) 0 :: (← walk p (init p) rows)
  | _ => none

def cases : List (List (List Nat)) :=
  [0,1,2,3].flatMap fun k =>
    [false,true].flatMap fun shown =>
      [false,true].map fun late =>
        [[k],[1],[2,1,1]] ++ (if shown then [[3]] else []) ++
        [[1],[2,2,2],[1]] ++ (if late then [[2,1,1]] else [[2,2,2]]) ++
        [[3],[2,3,3],[3],[2,1,1],[3]]

#print axioms init_inv
#print axioms step_inv
#print axioms all_prefixes
#print axioms stale_unchanged
#print axioms only_current_can_replace
#print axioms switch_discards_pending
#print axioms delivery_progress
#print axioms first_after_switch
#print axioms held_not_resubmitted
#print axioms no_hold
#print axioms reopen_keeps_still
#print axioms duplicate_policy
#print axioms reverse_frame

end IXFeed
