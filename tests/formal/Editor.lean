/- 编辑器纯文字查找与整段替换。一次命中占一个 x，替换为 y，前后固定文字不含这两个符号。
   宿主可在只读状态请求替换。行标记、查找总数和实际修改数量是三个不同的观察量。 -/
namespace IXEditor

def shown (budget total : Nat) := min budget total
def remaining (budget total : Nat) := total - shown budget total

theorem exact_until (k n : Nat) (h : n ≤ k) : shown k n = n := Nat.min_eq_right h

theorem residual (k n : Nat) :
    0 < remaining k n ↔ k < n := by unfold remaining shown; omega

theorem conservation (k n : Nat) :
    remaining k n + shown k n = n := by unfold remaining shown; omega

theorem more_than_displayed (k n : Nat) (h : k < n) :
    shown k n < n := by unfold shown; omega

def secondVisible (budget first second : Nat) :=
  first < shown budget (first + second)

theorem later_line (budget first second : Nat) :
    secondVisible budget first second ↔ first < budget ∧ 0 < second := by
  unfold secondVisible shown
  omega

structure State where
  hits : Nat
  changed : Nat
  past : List Nat := []
  future : List Nat := []
  deriving DecidableEq

def edit (s : State) (budget : Nat) (locked : Bool) : State :=
  let n := shown budget (s.hits - s.changed)
  if locked ∨ n = 0 then s
  else ⟨s.hits,s.changed+n,s.changed::s.past,[]⟩

def undo (s : State) : State :=
  match s.past with
  | [] => s
  | x :: xs => ⟨s.hits,x,xs,s.changed::s.future⟩

def redo (s : State) : State :=
  match s.future with
  | [] => s
  | x :: xs => ⟨s.hits,x,s.changed::s.past,xs⟩

theorem readonly (s : State) (k : Nat) : edit s k true = s := by simp [edit]

theorem bounded_edit (s : State) (k : Nat) (h : s.changed ≤ s.hits) (lock : Bool) :
    (edit s k lock).changed ≤ s.hits := by
  simp only [edit,shown]
  split <;> (try dsimp) <;> omega

theorem full_when_covered (s : State) (k : Nat) (h : s.changed ≤ s.hits)
    (cover : s.hits - s.changed ≤ k) :
    (edit s k false).changed = s.hits := by
  simp only [edit,exact_until _ _ cover]
  simp
  split <;> (try dsimp) <;> omega

theorem undo_after_edit (s : State) (k : Nat) (positive : 0 < k) (more : s.changed < s.hits) :
    let u := undo (edit s k false)
    u.changed = s.changed ∧ u.past = s.past ∧ redo u = edit s k false := by
  have h : shown k (s.hits-s.changed) ≠ 0 := by unfold shown; omega
  simp [edit,h,undo,redo]

theorem capped_edit (n k : Nat) :
    let s : State := {hits := n, changed := 0}
    (edit s k false).changed = shown k n := by
  simp [edit]
  split <;> (try dsimp) <;> omega

-- 旧版会把高亮索引当作可编辑全集，保留旧的零缓存见证。
def cached (s : State) := s.hits - s.changed
def legacyEdit (s : State) (opened : Bool) (known : Nat) (locked : Bool) :=
  edit s (if opened then 20000 else known) locked

theorem cached_empty (s : State) : legacyEdit s false 0 false = s := by
  simp [legacyEdit,edit,shown]

-- 刷新完成后按全文索引替换，不依赖是否打开浮条或当前可见范围。
def applyEdit (s : State) (locked : Bool) := edit s (cached s) locked

theorem refresh_matches_button (s : State) :
    applyEdit s false = edit s s.hits false := by
  unfold applyEdit cached edit shown
  rw [Nat.min_self,Nat.min_eq_right (Nat.sub_le _ _)]

theorem all_hits (s : State) (valid : s.changed ≤ s.hits) :
    (applyEdit s false).changed = s.hits :=
  full_when_covered _ _ valid (Nat.le_refl _)

theorem past_budget (n : Nat) (h : 20000 < n) :
    let s : State := {hits := n, changed := 0}
    (legacyEdit s true 0 false).changed < (applyEdit s false).changed := by
  dsimp [legacyEdit]
  rw [all_hits _ (Nat.zero_le n),capped_edit]
  exact more_than_displayed _ _ h

theorem later_indexed (a b : Nat) (hb : 0 < b) :
    secondVisible (a+b) a b := (later_line _ _ _).2 ⟨by omega,hb⟩

def observe (s : State) (opened : Bool) :=
  [if opened then 7 else 2,s.hits,s.changed,s.hits-s.changed,
   (!s.past.isEmpty).toNat,(!s.future.isEmpty).toNat] ++ (if opened then [] else [cached s])

def walk (s : State) (opened : Bool) : List (List Nat) → Option (List (List Nat))
  | [] => some [observe s opened]
  | row :: rows => do
    let t ← match row with
      | [3,0] => some (applyEdit s false)
      | [3,1] => some (applyEdit s true)
      | [4] => some (undo s)
      | [5] => some (redo s)
      | [6] => some s
      | _ => none
    return observe s opened :: (← walk t opened rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [[0,n]] => some [[0,n,cached {hits := n, changed := 0}]]
  | [[1,a,b]] =>
    if a > 0 ∧ b > 0 then
      some [[1,a,b,1,if a < shown (a+b) (a+b) then 1 else 0]]
    else none
  | [mode,n] :: rows =>
    if mode = 2 ∨ mode = 7 then
      walk {hits := n, changed := 0} (mode == 7) rows
    else none
  | _ => none

def cases : List (List (List Nat)) :=
  [[[0,0]],[[0,19999]],[[0,20000]],[[0,20010]],[[1,1999,2]],[[1,2010,5]],
   [[2,206],[3,0],[4],[3,0],[4],[5]],[[7,20002],[3,0],[4],[5]]] ++
    [0,1,2,99,100,101,205].map fun n =>
      [[7,n],[3,1],[3,0],[4],[5],[4],[3,1],[3,0],[5]]

#print axioms exact_until
#print axioms residual
#print axioms conservation
#print axioms more_than_displayed
#print axioms later_line
#print axioms readonly
#print axioms bounded_edit
#print axioms full_when_covered
#print axioms undo_after_edit
#print axioms capped_edit
#print axioms all_hits
#print axioms past_budget
#print axioms later_indexed
#print axioms cached_empty
#print axioms refresh_matches_button

end IXEditor
