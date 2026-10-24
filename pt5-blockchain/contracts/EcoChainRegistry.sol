// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

import "@openzeppelin/contracts/access/AccessControl.sol";
import "@openzeppelin/contracts/token/ERC20/ERC20.sol";

// Registra etapas de DPP y emite tokens ECO por reciclaje.
contract EcoChainRegistry is ERC20, AccessControl {
    // Permiso para escribir etapas y registrar reciclajes.
    bytes32 public constant RELAYER_ROLE = keccak256("RELAYER_ROLE");

    // Datos almacenados para cada etapa del producto.
    struct DppStep {
        uint16 version;
        bytes32 companyId;
        bytes32 stepType;
        bytes32 dataDigest;
        uint64 recordedAt;
        address recordedBy;
    }

    // Hash de cada etapa indexada por producto y version.
    mapping(bytes32 => mapping(uint16 => bytes32)) private _anchors;
    // Emisor de la credencial de cada etapa.
    mapping(bytes32 => mapping(uint16 => address)) public signerOf;
    // Historial de etapas por producto.
    mapping(bytes32 => DppStep[]) private _steps;
    // Productos que ya han recibido recompensa.
    mapping(bytes32 => bool) public recycled;
    // Emisores autorizados para firmar credenciales.
    mapping(address => bool) public trustedIssuers;
    // Empresa asociada a cada cuenta autorizada.
    mapping(address => bytes32) public companyIdOf;
    // Empresas registradas.
    mapping(bytes32 => bool) public registeredCompanies;

    // Eventos emitidos al registrar etapas, empresas, emisores y reciclajes.
    event DppAnchored(
        bytes32 indexed dppKey,
        uint16 version,
        bytes32 indexed companyId,
        bytes32 stepType,
        bytes32 digest,
        address indexed recordedBy
    );
    event Recycled(bytes32 indexed dppKey, address indexed citizen, uint256 amount);
    event IssuerSet(address indexed issuer, bool trusted);
    event CompanySet(bytes32 indexed companyId, address indexed account, bool enabled);

    // Inicializa el token, el admin y la primera empresa autorizada.
    constructor(address relayer, bytes32 companyId) ERC20("EcoChain Token", "ECO") {
        _grantRole(DEFAULT_ADMIN_ROLE, msg.sender);
        _setCompany(companyId, relayer, true);
    }

    // Devuelve el numero de decimales del token ECO.
    function decimals() public pure override returns (uint8) {
        return 0;
    }

    // Autoriza o revoca un emisor de credenciales.
    function setIssuer(address issuer, bool trusted) external onlyRole(DEFAULT_ADMIN_ROLE) {
        trustedIssuers[issuer] = trusted;
        emit IssuerSet(issuer, trusted);
    }

    // Registra o revoca una cuenta de empresa.
    function setCompany(bytes32 companyId, address account, bool enabled)
        external
        onlyRole(DEFAULT_ADMIN_ROLE)
    {
        _setCompany(companyId, account, enabled);
    }

    // Implementacion interna del registro de empresas.
    function _setCompany(bytes32 companyId, address account, bool enabled) internal {
        require(companyId != bytes32(0), "empty company id");
        require(account != address(0), "zero address");

        if (enabled) {
            require(companyIdOf[account] == bytes32(0), "account already assigned");
            companyIdOf[account] = companyId;
            registeredCompanies[companyId] = true;
            _grantRole(RELAYER_ROLE, account);
        } else {
            require(companyIdOf[account] == companyId, "company mismatch");
            delete companyIdOf[account];
            _revokeRole(RELAYER_ROLE, account);
        }

        emit CompanySet(companyId, account, enabled);
    }

    // Registra una etapa con la firma validada fuera de la cadena.
    function anchorDpp(
        bytes32 dppKey,
        uint16 version,
        bytes32 companyId,
        bytes32 stepType,
        bytes32 dataDigest
    )
        external
        onlyRole(RELAYER_ROLE)
    {
        _anchor(dppKey, version, companyId, stepType, dataDigest);
    }

    // Registra una etapa y verifica la firma del emisor en el contrato.
    function anchorDppSigned(
        bytes32 dppKey,
        uint16 version,
        bytes32 credentialDigest,
        bytes32 companyId,
        bytes32 stepType,
        bytes32 signingHash,
        uint8 v,
        bytes32 r,
        bytes32 s
    ) external onlyRole(RELAYER_ROLE) {
        require(companyIdOf[msg.sender] == companyId, "company mismatch");
        address signer = ecrecover(signingHash, v, r, s);
        require(signer != address(0) && trustedIssuers[signer], "untrusted signer");
        _anchor(dppKey, version, companyId, stepType, credentialDigest);
        signerOf[dppKey][version] = signer;
    }

    // Guarda el hash y anade la etapa al historial del producto.
    function _anchor(
        bytes32 dppKey,
        uint16 version,
        bytes32 companyId,
        bytes32 stepType,
        bytes32 digest
    ) internal {
        require(companyIdOf[msg.sender] == companyId, "company mismatch");
        require(digest != bytes32(0), "empty digest");
        require(_anchors[dppKey][version] == bytes32(0), "already anchored");
        _anchors[dppKey][version] = digest;
        _steps[dppKey].push(
            DppStep({
                version: version,
                companyId: companyId,
                stepType: stepType,
                dataDigest: digest,
                recordedAt: uint64(block.timestamp),
                recordedBy: msg.sender
            })
        );
        emit DppAnchored(dppKey, version, companyId, stepType, digest, msg.sender);
    }

    // Devuelve el hash de una etapa.
    function getAnchor(bytes32 dppKey, uint16 version) external view returns (bytes32) {
        return _anchors[dppKey][version];
    }

    // Devuelve una etapa concreta del historial.
    function getStep(bytes32 dppKey, uint16 version) external view returns (DppStep memory) {
        uint256 length = _steps[dppKey].length;
        for (uint256 index = 0; index < length; index++) {
            if (_steps[dppKey][index].version == version) {
                return _steps[dppKey][index];
            }
        }
        revert("step not found");
    }

    // Devuelve todas las etapas de un producto.
    function getSteps(bytes32 dppKey) external view returns (DppStep[] memory) {
        return _steps[dppKey];
    }

    // Devuelve la etapa mas reciente de un producto.
    function getLatestStep(bytes32 dppKey) external view returns (DppStep memory) {
        uint256 length = _steps[dppKey].length;
        require(length > 0, "no steps");
        return _steps[dppKey][length - 1];
    }

    // Marca el producto como reciclado y emite tokens ECO al ciudadano.
    function recordRecycling(bytes32 dppKey, address citizen, uint256 amount)
        external
        onlyRole(RELAYER_ROLE)
    {
        require(citizen != address(0), "zero address");
        require(!recycled[dppKey], "already recycled");
        recycled[dppKey] = true;
        _mint(citizen, amount);
        emit Recycled(dppKey, citizen, amount);
    }
}