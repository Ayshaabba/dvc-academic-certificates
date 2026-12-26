// SPDX-License-Identifier: MIT
pragma solidity ^0.8.20;

// The smart contract of the project. Every node runs it for every call.
// msg.sender is the address of the key that signed the call.
contract AcademicCertificates {
    address public authority;
    mapping(address => string) public registered;     // university  => name
    mapping(string => string) public fingerprintOf;   // certificate => SHA-256
    mapping(string => address) public issuerOf;       // certificate => university
    mapping(string => string) public revoked;         // certificate => reason

    event UniversityRegistered(address university, string name);
    event CertificateIssued(string certId, string fingerprint, address university);
    event CertificateRevoked(string certId, string reason);

    // Runs once, when the contract is deployed
    constructor() {
        authority = msg.sender;
    }

    function registerUniversity(address university, string calldata name) external {
        require(msg.sender == authority, "only the authority can register a university");
        require(isEmpty(registered[university]), "this university is already registered");
        require(!isEmpty(name), "the name is missing");
        registered[university] = name;
        emit UniversityRegistered(university, name);
    }

    function issue(string calldata certId, string calldata fingerprint) external {
        require(!isEmpty(registered[msg.sender]), "only a registered university can issue a certificate");
        require(!isEmpty(fingerprint), "the fingerprint is missing");
        require(isEmpty(fingerprintOf[certId]), "this certificate was already issued");
        fingerprintOf[certId] = fingerprint;
        issuerOf[certId] = msg.sender;
        emit CertificateIssued(certId, fingerprint, msg.sender);
    }

    function revoke(string calldata certId, string calldata reason) external {
        require(issuerOf[certId] == msg.sender, "only the university that issued it can revoke it");
        require(isEmpty(revoked[certId]), "this certificate is already revoked");
        require(!isEmpty(reason), "a reason is needed");
        revoked[certId] = reason;
        emit CertificateRevoked(certId, reason);
    }

    // Free to call: it only reads, so it needs no transaction
    function verify(string calldata certId, string calldata fingerprint) external view returns (string memory) {
        if (isEmpty(fingerprintOf[certId])) return "NOT GENUINE: not issued";
        if (keccak256(bytes(fingerprintOf[certId])) != keccak256(bytes(fingerprint))) return "NOT GENUINE: content was changed";
        if (!isEmpty(revoked[certId])) return "NOT GENUINE: revoked";
        return "GENUINE";
    }

    function isEmpty(string memory text) private pure returns (bool) {
        return bytes(text).length == 0;
    }
}
