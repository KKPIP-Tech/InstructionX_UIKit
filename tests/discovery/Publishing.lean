/- 公开 save() 使用同目录暂存再替换。调度只推进一位写入者的一个阶段。
   对应 desktop/persistence.py 保存中的 write_text 完成、os.replace 返回以及 finally 结束。
   文件内容取自磁盘。0 缺失，1 甲，2 乙，3 原件。结果 0 未替换，1 成功，2 找不到源。
   暂不拆开单次文件写入或 exists 与 unlink。无额外的文件系统错误或外部写入者。 -/
namespace Subject
open InvariantSearch

structure State where
  phaseA : Nat := 0
  phaseB : Nat := 0
  temp : Nat := 0
  target : Nat := 3
  statusA : Nat := 0
  statusB : Nat := 0
  removedOther : Bool := false
  deriving DecidableEq, Hashable

def advance (s : State) (a : Bool) : Option State :=
  let id := if a then 1 else 2
  let phase := if a then s.phaseA else s.phaseB
  let u := if a then {s with phaseA := phase+1} else {s with phaseB := phase+1}
  match phase with
  | 0 => some {u with temp := id}
  | 1 =>
    let ok := s.temp != 0
    let result := if ok then 1 else 2
    let t := {u with target := if ok then s.temp else s.target, temp := 0}
    some (if a then {t with statusA := result} else {t with statusB := result})
  | 2 =>
    let t := {u with temp := 0}
    -- 观察者只比较清理动作前后的目录，不参与下一步的决定。
    let lost := s.temp != 0 && s.temp != id && t.temp == 0
    some {t with removedOther := s.removedOther || lost}
  | _ => none

-- 清理仅能移除自己的暂存内容。允许多位写入者按不同顺序完成。
def violates (s : State) : Bool := s.removedOther

def model : Model State :=
  ⟨{}, ["nextA","nextB"], fun s i => advance s (i == 0), violates⟩

def view (s : State) :=
  [s.phaseA, s.phaseB, s.temp, s.target, s.statusA, s.statusB, s.removedOther.toNat]

-- 不管初态的另一个线程走到哪一步，处在清理阶段的写入者都会移走另一方的暂存内容。
theorem cleanup_takes_other (s : State) (a : Bool)
    (phase : (if a then s.phaseA else s.phaseB) = 2)
    (other : s.temp = if a then 2 else 1) :
    ∃ t, advance s a = some t ∧ t.temp = 0 ∧ t.removedOther = true := by
  cases a <;> simp_all [advance]

-- 建议策略的局部验证。两个不同暂存位置有各自独立的所有权。
-- 不假设实际系统提供独占创建，亦不把内存中的比较当成原子文件操作。
def eraseOwned (owner : Nat) (slots : Nat → Nat) : Nat → Nat :=
  fun i => if i == owner then 0 else slots i

theorem own_removal (slots : Nat → Nat) (owner other : Nat) (h : other ≠ owner) :
    eraseOwned owner slots owner = 0 ∧ eraseOwned owner slots other = slots other := by
  simp [eraseOwned,h]

#print axioms cleanup_takes_other
#print axioms own_removal
end Subject
