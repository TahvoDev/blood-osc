use rosc::{decoder, encoder, OscMessage, OscPacket, OscType};

fn main() {
    let mut sum = 0_i64;
    for i in 0..1_000_000 {
        let packet = OscPacket::Message(OscMessage {
            addr: "/mix".into(),
            args: vec![
                OscType::Int(i),
                OscType::Float(0.5),
                OscType::String("gain".into()),
            ],
        });
        let wire = encoder::encode(&packet).unwrap();
        let (rest, decoded) = decoder::decode_udp(&wire).unwrap();
        assert!(rest.is_empty());
        let OscPacket::Message(msg) = decoded else { panic!() };
        assert_eq!(msg.addr, "/mix");
        let [OscType::Int(n), OscType::Float(f), OscType::String(s)] = msg.args.as_slice() else {
            panic!()
        };
        assert_eq!(*f, 0.5);
        assert_eq!(s, "gain");
        sum += i64::from(*n);
    }
    println!("{sum}");
}
