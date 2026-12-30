/- 像素列采样。Nat 的结论给出精确分组，不假设整除、数据有序或宽度固定。
   原生测试分别核实抽样下标、逐列聚合极值及无需采样的视口。 -/
namespace IXChart

def ceilDiv (k m : Nat) := (k + m - 1) / m
def cut (n m c : Nat) := ceilDiv (c * n) m
def column (n m i : Nat) := i * m / n
def Contains (n m c i : Nat) := cut n m c ≤ i ∧ i < cut n m (c+1)

theorem rounded_bound (k m i : Nat) (hm : 0 < m) :
    ceilDiv k m ≤ i ↔ k ≤ i * m := by
  unfold ceilDiv
  rw [← Nat.lt_succ_iff, Nat.div_lt_iff_lt_mul hm, Nat.succ_mul]
  omega

theorem column_iff (n m c i : Nat) (hn : 0 < n) (hm : 0 < m) :
    Contains n m c i ↔ column n m i = c := by
  unfold Contains cut column
  rw [rounded_bound _ _ _ hm, ← Nat.not_le, rounded_bound _ _ _ hm,
    ← Nat.le_div_iff_mul_le hn, ← Nat.le_div_iff_mul_le hn]
  omega

theorem in_range (n m i : Nat) (hi : i < n) (hm : 0 < m) :
    column n m i < m := by
  unfold column
  rw [Nat.div_lt_iff_lt_mul (by omega : 0 < n), Nat.mul_comm m n]
  exact Nat.mul_lt_mul_of_pos_right hi hm

theorem covered_once (n m i : Nat) (hi : i < n) (hm : 0 < m) :
    ∃ c, c < m ∧ Contains n m c i ∧ ∀ d, Contains n m d i → d = c := by
  refine ⟨column n m i, in_range n m i hi hm, ?_, ?_⟩
  · exact (column_iff n m _ i (by omega) hm).mpr rfl
  · intro d hd
    exact ((column_iff n m d i (by omega) hm).mp hd).symm

theorem no_empty_column (n m c : Nat) (hm : 0 < m) (h : m ≤ n) :
    cut n m c < cut n m (c+1) := by
  unfold cut
  rw [← Nat.not_le, rounded_bound _ _ _ hm, Nat.succ_mul]
  have left : ceilDiv (c*n) m * m ≤ c*n + m - 1 :=
    (Nat.le_div_iff_mul_le hm).mp (Nat.le_refl _)
  omega

theorem first (n m : Nat) (hm : 0 < m) : cut n m 0 = 0 := by
  apply Nat.eq_zero_of_le_zero
  rw [cut, rounded_bound _ _ _ hm]
  simp

theorem last (n m : Nat) (hm : 0 < m) : cut n m m = n := by
  have upper : cut n m m ≤ n := by
    rw [cut, rounded_bound _ _ _ hm, Nat.mul_comm]
    exact Nat.le_refl _
  have lower := (rounded_bound (m*n) m (cut n m m) hm).mp (Nat.le_refl _)
  rw [Nat.mul_comm m n] at lower
  exact Nat.le_antisymm upper (Nat.le_of_mul_le_mul_right lower hm)

def midpoint (l r : Nat) := (l + r - 1) / 2

theorem representative_inside (l r : Nat) (h : l < r) :
    l ≤ midpoint l r ∧ midpoint l r < r := by
  unfold midpoint
  omega

-- 一行查询含样本数、像素列数、要检查的列和尖峰下标。没有压缩时同样保留观测。
def query : List Nat → Option (List Nat)
  | [n,m,c,i] =>
    if m < 2 ∨ n ≤ m then some [0,n]
    else if c < m ∧ i < n then
      let l := cut n m c
      let r := cut n m (c+1)
      some [1,l,r,midpoint l r,column n m i]
    else none
  | _ => none

theorem bypass (n m c i : Nat) (h : m < 2 ∨ n ≤ m) :
    query [n,m,c,i] = some [0,n] := by simp [query, h]

def replay (rows : List (List Nat)) := rows.mapM query

def cases : List (List (List Nat)) :=
  [(3,2),(7,3),(18,6),(50,22),(101,19),(64,63)].map fun (n,m) =>
    (List.range m).flatMap fun c =>
      let l := cut n m c
      let r := cut n m (c+1) - 1
      if l = r then [[n,m,c,l]] else [[n,m,c,l], [n,m,c,r]]

#print axioms rounded_bound
#print axioms column_iff
#print axioms in_range
#print axioms covered_once
#print axioms no_empty_column
#print axioms first
#print axioms last
#print axioms representative_inside
#print axioms bypass

end IXChart
