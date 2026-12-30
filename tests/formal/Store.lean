/- 布局存盘的目录状态。0 表示文件不存在，正数标识写完的内容。
   模型只在一次写完、替换或清理后取样。并不假定整个保存操作原子。 -/
namespace IXStore

abbrev Files := Nat → Nat
def put (s : Files) (k v : Nat) : Files := fun j => if j = k then v else s j

def publish (s : Files) (src dst : Nat) : Files :=
  if s src = 0 then s else put (put s dst (s src)) src 0

theorem own_content (s : Files) (src dst x : Nat) (ne : dst ≠ src) (hx : x ≠ 0) :
    publish (put s src x) src dst dst = x := by simp [publish, put, ne, hx]

theorem third_path (s : Files) (src dst other : Nat)
    (a : other ≠ src) (b : other ≠ dst) :
    publish s src dst other = s other := by
  unfold publish
  split <;> simp [put, a, b]

theorem abort_keeps_original (s : Files) (src dst x : Nat) (h : dst ≠ src) :
    put (put s src x) src 0 dst = s dst := by simp [put,h]

theorem missing_source (s : Files) (src dst : Nat) (h : s src = 0) :
    publish s src dst = s := by simp [publish,h]

theorem consumed (s : Files) (src dst : Nat) :
    publish s src dst src = 0 := by
  unfold publish
  split <;> simp_all [put]

theorem distinct_slots (s : Files) (a b dst x y : Nat)
    (ab : a ≠ b) (da : dst ≠ a) (hx : x ≠ 0) :
    publish (put (put s a x) b y) a dst dst = x := by simp [publish,put,ab,da,hx]

theorem pending_survives (s : Files) (a b dst x y : Nat)
    (ba : b ≠ a) (bd : b ≠ dst) :
    publish (put (put s a x) b y) a dst b = y := by
  rw [third_path _ _ _ _ ba bd]
  simp [put]

-- 固定名称共享暂存文件时，先完成的写入者可能发布后到的内容，后者又失去源文件。
theorem shared_slot (s : Files) (src dst x y : Nat)
    (ne : dst ≠ src) (different : x ≠ y) (hy : y ≠ 0) :
    let z := publish (put (put s src x) src y) src dst
    z dst ≠ x ∧ z dst = y ∧ z src = 0 ∧ publish z src dst = z := by
  dsimp
  rw [own_content _ _ _ _ ne hy, consumed, missing_source _ _ _ (consumed _ _ _)]
  exact ⟨Ne.symm different,rfl,rfl,rfl⟩

theorem occupied_neighbor (s : Files) (src dst x : Nat) (existsAlready : s src ≠ 0) :
    publish (put s src x) src dst src ≠ s src := by
  rw [consumed]
  exact Ne.symm existsAlready

theorem two_successes (s : Files) (a b dst x y : Nat)
    (ab : a ≠ b) (da : dst ≠ a) (db : dst ≠ b) (hx : x ≠ 0) (hy : y ≠ 0) :
    let first := publish (put (put s a x) b y) a dst
    first dst = x ∧ publish first b dst dst = y := by
  dsimp
  refine ⟨distinct_slots _ _ _ _ _ _ ab da hx, ?_⟩
  have hb := pending_survives s a b dst x y (Ne.symm ab) (Ne.symm db)
  rw [publish, hb, if_neg hy]
  simp [put,db]

-- 两次重叠保存的屏障固定在甲写完、乙写完、甲返回、乙返回。目标槽 1、2，暂存槽 3、4。
def both (shared : Nat) : List (List Nat) :=
  let b := if shared = 1 then 1 else 2
  let start := put (put (fun _ => 0) 1 1) b 1
  let first := put start 3 2
  let second := put first 4 3
  let returned := publish second 3 1
  let done := publish returned 4 b
  let out := fun (s : Files) ok => [1,s 1,s b,s 3,s 4,ok]
  [out first 0, out second 0, out returned 1, out done (if returned 4 = 0 then 2 else 1)]

def out (s : Files) (result : Nat) := [0,s 1,s 3,result]

def walk (s : Files) : List (List Nat) → Option (List (List Nat))
  | [] => some []
  | [5,x+1] :: rows => do
    let t := publish (put s 4 (x+1)) 4 1
    return out t 1 :: (← walk t rows)
  | [6,x+1] :: rows => do
    let t := put (put s 4 (x+1)) 4 0
    return out t 2 :: (← walk t rows)
  | _ => none

def replay : List (List Nat) → Option (List (List Nat))
  | [[1,k],[2],[3],[4]] => if k ≤ 1 then some (both k) else none
  | [0,x,y] :: rows => do
    let s := put (put (fun _ => 0) 1 x) 3 y
    return out s 0 :: (← walk s rows)
  | _ => none

def cases : List (List (List Nat)) :=
  [[1,0],[2],[3],[4]] :: ([0,1,3].flatMap fun start =>
    [5,6].flatMap fun a => [5,6].map fun b =>
      [[0,start,0],[a,2],[b,3],[5,4]])

#print axioms two_successes
#print axioms own_content
#print axioms third_path
#print axioms abort_keeps_original
#print axioms missing_source
#print axioms consumed
#print axioms distinct_slots
#print axioms pending_survives
#print axioms shared_slot
#print axioms occupied_neighbor

end IXStore
