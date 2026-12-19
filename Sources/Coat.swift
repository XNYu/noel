enum Coat: Int, CaseIterable {
    case orange = 0, calico, black, tuxedo, brownTabby

    var title: String {
        switch self {
        case .orange: return "Orange Tabby"
        case .calico: return "Calico"
        case .black: return "Black"
        case .tuxedo: return "Tuxedo"
        case .brownTabby: return "Brown Tabby & White"
        }
    }
}
