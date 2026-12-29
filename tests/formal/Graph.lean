/- 蓝图的批量删除与历史。组中的节点保持原始次序，空组仍存在。
   假定每条边和组成员均引用当前节点，证明执行任意删除后仍保持此约束。 -/
namespace IXGraph

structure Edge where
  key : Nat
  src : Nat
  dst : Nat
  deriving DecidableEq

structure Graph where
  nodes : List Nat
  edges : List Edge
  groups : List (List Nat)
  deriving DecidableEq

def valid (g : Graph) : Prop :=
  (∀ e ∈ g.edges, e.src ∈ g.nodes ∧ e.dst ∈ g.nodes) ∧
  (∀ group ∈ g.groups, ∀ k ∈ group, k ∈ g.nodes)

def keep (remove : List Nat) (values : List Nat) :=
  values.filter fun k => k ∉ remove

def erase (g : Graph) (ns es : List Nat) : Graph :=
  ⟨keep ns g.nodes, g.edges.filter fun e => e.key ∉ es ∧ e.src ∉ ns ∧ e.dst ∉ ns,
   g.groups.map (keep ns)⟩

theorem exact_nodes (g : Graph) (ns es : List Nat) (k : Nat) :
    k ∈ (erase g ns es).nodes ↔ k ∈ g.nodes ∧ k ∉ ns := by simp [erase,keep]

theorem exact_edges (g : Graph) (ns es : List Nat) (e : Edge) :
    e ∈ (erase g ns es).edges ↔ e ∈ g.edges ∧ e.key ∉ es ∧ e.src ∉ ns ∧ e.dst ∉ ns := by
  simp [erase]

theorem groups_survive (g : Graph) (ns es : List Nat) :
    (erase g ns es).groups.length = g.groups.length := by simp [erase]

theorem keep_order (ns xs : List Nat) : (keep ns xs).Sublist xs := by
  exact List.filter_sublist

theorem closed (g : Graph) (ns es : List Nat) (h : valid g) : valid (erase g ns es) := by
  constructor
  · intro e he
    obtain ⟨member,_,src,dst⟩ := (exact_edges _ _ _ _).mp he
    obtain ⟨l,r⟩ := h.1 e member
    exact ⟨(exact_nodes _ _ _ _).mpr ⟨l,src⟩,(exact_nodes _ _ _ _).mpr ⟨r,dst⟩⟩
  · intro group inGroups k member
    obtain ⟨orig,hg,rfl⟩ := List.mem_map.mp inGroups
    have hk : k ∈ orig ∧ k ∉ ns := by simpa [keep] using member
    exact (exact_nodes _ _ _ _).mpr ⟨h.2 _ hg _ hk.1,hk.2⟩

theorem idempotent (g : Graph) (ns es : List Nat) :
    erase (erase g ns es) ns es = erase g ns es := by
  simp [erase,keep,List.filter_filter,Function.comp_def]

structure State where
  current : Graph
  past : List Graph := []
  future : List Graph := []
  deriving DecidableEq

def applyRemoval (s : State) (ns es : List Nat) : State :=
  let g := erase s.current ns es
  if g = s.current then s else ⟨g, s.current :: s.past, []⟩

def undo (s : State) : State :=
  match s.past with
  | [] => s
  | x :: xs => ⟨x,xs,s.current::s.future⟩

def redo (s : State) : State :=
  match s.future with
  | [] => s
  | x :: xs => ⟨x,s.current::s.past,xs⟩

theorem no_change_preserves_future (s : State) (ns es : List Nat)
    (h : erase s.current ns es = s.current) :
    applyRemoval s ns es = s := by simp [applyRemoval,h]

theorem restore (s : State) (ns es : List Nat) (h : erase s.current ns es ≠ s.current) :
    let next := applyRemoval s ns es
    (undo next).current = s.current ∧ (undo next).past = s.past ∧ redo (undo next) = next := by
  simp [applyRemoval,h,undo,redo]

def initial : Graph :=
  ⟨[1,2,3,4], [⟨5,1,2⟩,⟨6,1,3⟩,⟨7,2,4⟩,⟨8,3,4⟩], [[3,1],[2,4]]⟩

theorem initial_valid : valid initial := by simp [valid,initial]

def view (s : State) (changed : Bool) :=
  let g := s.current
  [changed.toNat, (!s.past.isEmpty).toNat, (!s.future.isEmpty).toNat] ++
    g.nodes ++ [0] ++ (g.edges.map Edge.key) ++ [0] ++ g.groups.flatMap (· ++ [0])

def walk (s : State) : List (List Nat) → Option (List (List Nat))
  | [] => some []
  | row :: rows => do
    let t ← match row with
      | 1 :: ids => some (applyRemoval s ids ids)
      | [2] => some (undo s)
      | [3] => some (redo s)
      | [4] => some {current := s.current}
      | _ => none
    return view t (decide (t.current ≠ s.current)) :: (← walk t rows)

def replay : List (List Nat) → Option (List (List Nat))
  | [0] :: rows => do
    let s : State := {current := initial}
    return view s false :: (← walk s rows)
  | _ => none

def cases : List (List (List Nat)) :=
  [1,2,3,4,5,6,7,8,9].flatMap fun a =>
    [1,4,6,8,9].map fun b => [[0],[1,a,b,a],[2],[1,9,9],[3],[4],[1,b],[2]]

#print axioms exact_nodes
#print axioms exact_edges
#print axioms groups_survive
#print axioms keep_order
#print axioms closed
#print axioms idempotent
#print axioms no_change_preserves_future
#print axioms restore
#print axioms initial_valid

end IXGraph
