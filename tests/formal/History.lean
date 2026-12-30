/- 撤销管理器的两栈计数。回调成功且不重入时，一个动作对应一个提交点。
   拒绝表示回调在产生副作用前失败。记录文本、标题和 Qt 信号由宿主回放另查。 -/
namespace IXHistory

structure State where
  cap : Nat
  past : Nat
  future : Nat
  deriving DecidableEq

inductive Event where
  | append | record | undo | redo | clear | reject
  | resize (value : Nat)
  deriving DecidableEq

def start (limit : Nat) : State := ⟨limit, 0, 0⟩

def step (s : State) : Event → State
  | .append | .record => ⟨s.cap, min s.cap (s.past + 1), 0⟩
  | .undo => if s.past = 0 then s else ⟨s.cap, s.past - 1, min s.cap (s.future + 1)⟩
  | .redo => if s.future = 0 then s else ⟨s.cap, min s.cap (s.past + 1), s.future - 1⟩
  | .clear => start s.cap
  | .reject => s
  | .resize n => if n = 0 then s else ⟨n, min n s.past, min n s.future⟩

def Bounded (s : State) : Prop := 0 < s.cap ∧ s.past + s.future ≤ s.cap

-- 只对没有调小容量的轨迹声称总容量上界。手动缩容仍是可执行的合法操作。
def NonShrinking (s : State) : Event → Prop
  | .resize n => s.cap ≤ n
  | _ => True

inductive Reach (cap : Nat) : State → Prop
  | init (pos : 0 < cap) : Reach cap (start cap)
  | next {s : State} {e : Event} (previous : Reach cap s)
      (allowed : NonShrinking s e) : Reach cap (step s e)

theorem init_bound (k : Nat) (h : 0 < k) : Bounded (start k) := by
  simp [Bounded, start, h]

theorem step_bound (s : State) (e : Event) (h : Bounded s)
    (allowed : NonShrinking s e) : Bounded (step s e) := by
  cases e <;> simp [Bounded, NonShrinking, step, start] at *
  all_goals (try split) <;> (try dsimp) <;> omega

theorem reachable_bound {k : Nat} {s : State} (p : Reach k s) : Bounded s := by
  induction p with
  | init pos => exact init_bound k pos
  | next _ allowed ih => exact step_bound _ _ ih allowed

theorem undo_redo (s : State) (h : Bounded s) (hp : 0 < s.past) :
    step (step s .undo) .redo = s := by
  obtain ⟨k, u, v⟩ := s
  simp [Bounded] at h hp
  have hv : min k (v+1) = v+1 := by omega
  simp [step, Nat.ne_of_gt hp, hv]
  omega

theorem redo_undo (s : State) (h : Bounded s) (hf : 0 < s.future) :
    step (step s .redo) .undo = s := by
  obtain ⟨k, u, v⟩ := s
  simp [Bounded] at h hf
  have hu : min k (u+1) = u+1 := by omega
  simp [step, Nat.ne_of_gt hf, hu]
  omega

theorem append_discards_future (s : State) :
    (step s .append).future = 0 ∧ step s .append = step s .record := by
  simp [step]

theorem reject_unchanged (s : State) : step s .reject = s := rfl

-- 缩容时分别截断两侧，保留距游标最近的命令。
theorem resize_each (s : State) (n : Nat) (hn : n > 0) :
    (step s (.resize n)).past ≤ n ∧ (step s (.resize n)).future ≤ n := by
  simp [step, Nat.ne_of_gt hn]
  omega

-- 即使宿主反复缩容、扩容，也要分别保证两栈有界。这里不再要求 NonShrinking。
def Each (s : State) := 0 < s.cap ∧ s.past ≤ s.cap ∧ s.future ≤ s.cap

theorem each_step (s : State) (e : Event) (h : Each s) : Each (step s e) := by
  cases e <;> simp [Each, step, start] at *
  all_goals (try split) <;> (try dsimp) <;> omega

theorem each_trace (s : State) (es : List Event) (h : Each s) :
    Each (es.foldl step s) := by
  induction es generalizing s with
  | nil => exact h
  | cons e _ ih => exact ih _ (each_step _ e h)

-- 保留旧行为作为对照，避免只证明主路径而排除用户可以执行的缩容。
def legacy (s : State) : Event → State
  | .undo => if s.past = 0 then s else ⟨s.cap, s.past - 1, s.future + 1⟩
  | e => step s e

theorem shrink_overflow (s : State) (n : Nat) (hn : 0 < n)
    (hp : 0 < s.past) (hf : n ≤ s.future) :
    (legacy (step s (.resize n)) .undo).future = n + 1 := by
  have ne : min n s.past ≠ 0 := by omega
  simp [legacy, step, Nat.ne_of_gt hn, ne]
  omega

def witness : List Event := [.append, .append, .undo, .resize 1, .undo]

theorem reachable_overflow :
    witness.foldl legacy (start 3) = ⟨1, 0, 2⟩ := by decide

theorem repaired_path :
    witness.foldl step (start 3) = ⟨1, 0, 1⟩ := by decide

-- 外部轨迹的首行是正容量。拒绝未知事件，避免以静默忽略换取一致。
def parse : List Nat → Option Event
  | [1] => some .append
  | [2] => some .record
  | [3] => some .undo
  | [4] => some .redo
  | [5] => some .clear
  | [6] => some .reject
  | [7,n] => some (.resize n)
  | _ => none

def readout (s : State) : List Nat := [s.cap, s.past, s.future]

def walk (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some [readout s]
  | row :: rows => do
    let e ← parse row
    return readout s :: (← walk (step s e) rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [k+1] :: rows => walk (start (k+1)) rows
  | _ => none

def cases : List (List (List Nat)) :=
  ([2,3,5].flatMap fun initial =>
    [1,2].map fun final =>
      [[initial],[1],[2],[1],[3],[7,final],[3],[3],[4],[4],[7,initial],[3],[1]]) ++
  [1, 2, 4].flatMap fun cap =>
    ([1,2,3,4,5].flatMap fun a =>
      [1,2,3,4,5].map fun b => [[cap],[a],[b],[3],[4],[7,cap+2],[1],[3]])

#print axioms init_bound
#print axioms step_bound
#print axioms reachable_bound
#print axioms undo_redo
#print axioms redo_undo
#print axioms append_discards_future
#print axioms reject_unchanged
#print axioms resize_each
#print axioms each_step
#print axioms each_trace
#print axioms repaired_path
#print axioms shrink_overflow
#print axioms reachable_overflow

end IXHistory
