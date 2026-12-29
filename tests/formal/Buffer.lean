/- 环形缓冲。写入和读取分别在同一把锁内完成，模型研究这些操作的串行次序。
   newest 从新到旧。removed 是证明辅助量，表示主动清空而非溢出丢弃的点数。 -/
namespace IXBuffer

structure State where
  newest : List Nat
  total : Nat
  lost : Nat
  removed : Nat
  deriving DecidableEq

def empty : State := ⟨[],0,0,0⟩

def write (cap : Nat) (s : State) (xs : List Nat) : State :=
  let active := xs.reverse ++ s.newest
  ⟨active.take cap, s.total + xs.length, s.lost + (active.length - cap), s.removed⟩

def clear (s : State) : State := ⟨[],s.total,s.lost,s.removed + s.newest.length⟩

def read (s : State) (limit : Nat) := (s.newest.take limit).reverse

def Valid (cap : Nat) (s : State) : Prop :=
  s.newest.length ≤ cap ∧ s.total = s.lost + s.removed + s.newest.length

inductive Reach (cap : Nat) : State → Prop
  | init : Reach cap empty
  | push {s} (h : Reach cap s) (xs : List Nat) : Reach cap (write cap s xs)
  | reset {s} (h : Reach cap s) : Reach cap (clear s)

theorem valid_empty (cap : Nat) : Valid cap empty := by simp [Valid, empty]

theorem valid_write (cap : Nat) (s : State) (xs : List Nat) (h : Valid cap s) :
    Valid cap (write cap s xs) := by
  simp [Valid, write] at *
  omega

theorem valid_clear (cap : Nat) (s : State) (h : Valid cap s) :
    Valid cap (clear s) := by
  simp [Valid, clear] at *
  omega

theorem accounting (cap : Nat) (s : State) (h : Reach cap s) : Valid cap s := by
  induction h with
  | init => exact valid_empty cap
  | push _ xs ih => exact valid_write cap _ xs ih
  | reset _ ih => exact valid_clear cap _ ih

theorem clear_preserves_counters (s : State) :
    (clear s).total = s.total ∧ (clear s).lost = s.lost ∧ (clear s).newest = [] := by
  simp [clear]

theorem empty_write (cap : Nat) (s : State) (h : Valid cap s) : write cap s [] = s := by
  simp [write, List.take_of_length_le h.1, Nat.sub_eq_zero_of_le h.1]

theorem last_batch (cap : Nat) (s : State) (xs : List Nat) (h : cap ≤ xs.length) :
    (write cap s xs).newest = xs.reverse.take cap := by
  exact List.take_append_of_le_length (by simpa using h)

theorem read_count (s : State) (limit : Nat) :
    (read s limit).length = min limit s.newest.length := by simp [read]

theorem short_batch (cap : Nat) (s : State) (xs : List Nat) (h : xs.length ≤ cap) :
    read (write cap s xs) xs.length = xs := by
  unfold read write
  rw [List.take_take, Nat.min_eq_left h, List.take_append_of_le_length (by simp)]
  rw [List.take_of_length_le (by simp), List.reverse_reverse]

-- 任意切批不改变最终完整窗口或累计计数。每批的 write 返回值依批次单独核对。
theorem partition (cap : Nat) (s : State) (xs ys : List Nat) :
    write cap (write cap s xs) ys = write cap s (xs ++ ys) := by
  have take : (ys.reverse ++ (xs.reverse ++ s.newest).take cap).take cap =
      (ys.reverse ++ (xs.reverse ++ s.newest)).take cap := by
    rw [List.take_append, List.take_take, Nat.min_eq_left (Nat.sub_le _ _)]
    exact List.take_append.symm
  simp only [write, List.reverse_append, List.append_assoc, take, State.mk.injEq,
    List.length_append, List.length_take, List.length_reverse]
  simp only [true_and, and_true, Nat.add_assoc]
  omega

inductive Event where
  | push (xs : List Nat)
  | reset
  | peek (limit : Nat)

def parse : List Nat → Option Event
  | 1 :: xs => some (.push xs)
  | [2] => some .reset
  | [3,k] => some (.peek k)
  | _ => none

def out (s : State) (written limit : Nat) : List Nat :=
  [s.total,s.lost,s.newest.length,written] ++ read s limit

def walk (cap : Nat) (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some []
  | row :: rows => do
    let e ← parse row
    let (t,w,k) := match e with
      | .push xs => (write cap s xs,min cap xs.length,cap)
      | .reset => (clear s,0,cap)
      | .peek count => (s,0,count)
    return out t w k :: (← walk cap t rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [k+1] :: rows => do return out empty 0 (k+1) :: (← walk (k+1) empty rows)
  | _ => none

def cases : List (List (List Nat)) :=
  [1,2,3,5,7].flatMap fun cap =>
    (List.range 7).map fun split =>
      let xs := [2,0,4,4,5,6]
      [[cap],1 :: xs.take split,[3,2],1 :: xs.drop split,[3,9],[2],[1,7],[3,1]]

#print axioms valid_empty
#print axioms valid_write
#print axioms valid_clear
#print axioms accounting
#print axioms clear_preserves_counters
#print axioms empty_write
#print axioms last_batch
#print axioms read_count
#print axioms short_batch
#print axioms partition

end IXBuffer
