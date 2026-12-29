/- 布局导入。数字是 JSON 解码后的输入类别，不把 bool、截断小数和非有限数当整数。
   allowed 是应当满足的迁移条件。actualStep 独立刻画当前迁移在跳过终点时的行为。
   回放只观察公开加载结果、诊断、保留面板和越界异常，不把异常认可为预期契约。 -/
namespace IXLayout

inductive Version where
  | integer (n : Nat)
  | flag (b : Bool)
  | fraction (floor : Nat)
  | overflow
  | other
  deriving DecidableEq

def strict : Version → Option Nat
  | .integer n => some n
  | _ => none

def converted : Version → Option Nat
  | .integer n | .fraction n => some n
  | .flag true => some 1
  | .flag false => some 0
  | _ => none

theorem only_integer (v : Version) (n : Nat) :
    strict v = some n ↔ v = .integer n := by cases v <;> simp [strict]

theorem numeric_compatible (n : Nat) :
    converted (.integer n) = strict (.integer n) := rfl

theorem bool_collision :
    converted (.flag true) = converted (.integer 1) ∧
    strict (.flag true) ≠ strict (.integer 1) := by decide

theorem fractional_collision (n : Nat) :
    converted (.fraction n) = converted (.integer n) ∧
    strict (.fraction n) ≠ strict (.integer n) := by simp [strict,converted]

def allowed (current target next : Nat) :=
  current < next ∧ next ≤ target

def actualStep (current target next : Nat) : Option Nat :=
  if current < next then some (min next target) else none

theorem accepted_progress (c t n : Nat) (h : allowed c t n) :
    actualStep c t n = some n ∧ t - n < t - c := by
  unfold actualStep
  unfold allowed at h
  rw [if_pos h.1, Nat.min_eq_left h.2]
  exact ⟨rfl, by omega⟩

theorem nonprogress (c t n : Nat) (h : n ≤ c) :
    actualStep c t n = none := by simp [actualStep,Nat.not_lt_of_ge h]

theorem overshoot (c t n : Nat) (before : c < t) (beyond : t < n) :
    actualStep c t n = some t ∧ ¬ allowed c t n := by
  unfold actualStep allowed
  rw [if_pos (Nat.lt_trans before beyond), Nat.min_eq_right (by omega)]
  exact ⟨rfl, by omega⟩

-- 不要求每次只进一版。凡合法推进的链，其长度不超过初始到目标的差。
inductive Migration (target : Nat) : Nat → List Nat → Prop
  | stop {c} : Migration target c []
  | next {c n ns} (h : allowed c target n) (rest : Migration target n ns) :
      Migration target c (n :: ns)

theorem finite_chain (c t : Nat) (path : List Nat) (h : Migration t c path) :
    path.length ≤ t - c := by
  induction h with
  | stop => simp
  | next step _ ih =>
    rw [List.length_cons]
    unfold allowed at step
    omega

-- 面板按项恢复。损坏项不应抹去其它独立面板。
def keep (xs : List (Option Nat)) := xs.filterMap id

theorem preserve_valid (xs : List (Option Nat)) (k : Nat) :
    k ∈ keep xs ↔ some k ∈ xs := by simp [keep]

theorem broken_is_local (left right : List (Option Nat)) :
    keep (left ++ none :: right) = keep left ++ keep right := by
  simp [keep]

-- 结果由版本（0 表示加载失败）、诊断、面板数及是否未捕获溢出组成。
def load (v : Version) : List Nat :=
  match v with
  | .overflow => [0,0,0,1]
  | _ => if converted v = some 1 then [1,0,0,0] else [0,1,0,0]

def query : List Nat → Option (List Nat)
  | [0,n] => some ([0,n] ++ load (.integer n))
  | [1,0] => some ([1,0] ++ load (.flag false))
  | [1,1] => some ([1,1] ++ load (.flag true))
  | [2,n] => some ([2,n] ++ load (.fraction n))
  | [3,0] => some ([3,0] ++ load .overflow)
  | [4,n] => some ([4,n] ++ load (.integer ((actualStep 0 1 n).getD 0)))
  | [5,n] => some ([5,n] ++ if n = 0 then [1,1,1,0] else [1,0,2,0])
  | [6,0] => some [6,0,0,0,0,1]
  | [7,0] => some ([7,0] ++ load .other)
  | _ => none

def replay (rows : List (List Nat)) := rows.mapM query

def cases : List (List (List Nat)) :=
  [[[0,1],[0,0],[0,2],[7,0]], [[4,1],[4,0]], [[1,0],[2,0],[2,2]]] ++
    [0,1,99,1080].map fun h => [[5,h],[5,0],[5,h+1]]

#print axioms only_integer
#print axioms numeric_compatible
#print axioms bool_collision
#print axioms fractional_collision
#print axioms accepted_progress
#print axioms nonprogress
#print axioms overshoot
#print axioms finite_chain
#print axioms preserve_valid
#print axioms broken_is_local

end IXLayout
